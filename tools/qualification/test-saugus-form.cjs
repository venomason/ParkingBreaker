const assert = require('node:assert/strict');
const { after, before, test } = require('node:test');
const { chromium } = require('../../web/node_modules/playwright');
const { resolveSaugusReview } = require('./saugus-form.cjs');

const values = {
    citation_number: 'PB-SIM-A0123',
    issuer_hint: 'TOWN OF SAUGUS, MA',
    issue_date: '2026-12-03',
    violation_description: 'Expired meter',
    stage: 'Initial appeal',
};
// Fields from the 00913b0 owner comparison. The fictional ticket suffix is replaced.
const reviewed = [
    ['citation_number', 'conflict', 'TICKET NUMBER: PB-SIM-A0123'],
    ['issuer_name', 'conflict', 'TOWN OF SAUGUS, MA'],
    ['issue_date', 'conflict', 'ISSUE DATE: 2026-12-03'],
    ['violation_text', 'conflict', 'VIOLATION: Expired meter'],
    ['issued_city', 'not_shown', null],
    ['issued_state', 'not_shown', null],
    ['stage_text', 'conflict', 'STAGE: Initial appeal'],
].map(([field, comparison, visibleText]) => ({ field, comparison, visible_text: visibleText }));

const choices = {
    citation_number: 'CONFIRMED_VALUE_STANDS',
    issuer_name: 'CONFIRMED_VALUE_STANDS',
    issue_date: 'CONFIRMED_VALUE_STANDS',
    violation_text: 'CONFIRMED_VALUE_STANDS',
    issued_city: 'ABSENCE_ACKNOWLEDGED',
    issued_state: 'ABSENCE_ACKNOWLEDGED',
    stage_text: 'CONFIRMED_VALUE_STANDS',
};

let browser;
before(async () => {
    browser = await chromium.launch({ channel: 'chrome', headless: true });
});
after(async () => {
    await browser?.close();
});

async function withReviewPage(options, action) {
    const page = await browser.newPage({ offline: true });
    try {
        await page.setContent(Object.entries(options).map(([field, choice]) => (
            `<select id="resolve-${field}"><option value="">Choose a resolution</option>` +
            `<option value="${choice}">${choice}</option></select>`
        )).join(''));
        await action(page);
    } finally {
        await page.close();
    }
}

async function readSelections(page) {
    return page.locator('select').evaluateAll(nodes => Object.fromEntries(
        nodes.map(node => [node.id.slice('resolve-'.length), node.value]),
    ));
}

test('the saved comparison resolves through all seven normal browser choices', async () => {
    await withReviewPage(choices, async page => {
        await resolveSaugusReview(page, reviewed, values);
        assert.deepEqual(await readSelections(page), choices);
    });
});

test('the runner stops on a changed character, date, issuer, or conflicting stage text', async () => {
    for (const [field, visibleText] of [
        ['citation_number', 'TICKET NUMBER: PB-SIM-AO123'],
        ['issue_date', 'ISSUE DATE: 2026-12-04'],
        ['issuer_name', 'TOWN OF SAUGUS, CA'],
        ['stage_text', 'STAGE: Initial appeal / Judicial review'],
    ]) {
        const changed = reviewed.map(item => item.field === field ? { ...item, visible_text: visibleText } : item);
        await withReviewPage(choices, async page => {
            await assert.rejects(resolveSaugusReview(page, changed, values), /Unexpected discrepancy/);
            assert((Object.values(await readSelections(page))).every(value => value === ''));
        });
    }
});

test('one unreadable field prevents all automatic test selections', async () => {
    const changed = reviewed.map(item => item.field === 'issue_date'
        ? { ...item, comparison: 'unreadable', visible_text: null }
        : item);
    await withReviewPage(choices, async page => {
        await assert.rejects(resolveSaugusReview(page, changed, values), /Unexpected discrepancy/);
        assert((Object.values(await readSelections(page))).every(value => value === ''));
    });
});

test('the runner requires every discrepancy and the exact corresponding UI action', async () => {
    const { issued_state: _missing, ...missing } = choices;
    const wrong = { ...choices, issued_state: 'CONFIRMED_VALUE_STANDS' };
    for (const options of [missing, wrong]) {
        await withReviewPage(options, async page => {
            await assert.rejects(resolveSaugusReview(page, reviewed, values), /browser must/);
            assert((Object.values(await readSelections(page))).every(value => value === ''));
        });
    }
});
