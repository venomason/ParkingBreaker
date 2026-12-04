const assert = require('node:assert/strict');

async function enterSaugusFacts(page, values) {
    for (const [field, value] of Object.entries(values)) {
        const input = page.locator('#fact-' + field);
        if (await input.inputValue() === value) continue;
        if (field === 'license_plate_state') {
            await input.fill('');
            await input.pressSequentially(value);
            await input.blur();
        } else {
            await input.fill(value);
        }
    }
    await page.locator('#fact-issuer_kind-government').check();
    for (const field of ['notice_date', 'printed_deadline']) {
        await page.locator('#fact-' + field + '-absent').check();
    }
    const mismatches = [];
    for (const [field, value] of Object.entries(values)) {
        if (await page.locator('#fact-' + field).inputValue() !== value) {
            mismatches.push(field);
        }
    }
    assert.deepEqual(mismatches, [], 'The settled form must match the fictional facts before comparison.');
}

async function resolveSaugusReview(page, reviewFields, values) {
    // These are the exact front-photo lines drawn by saugus_ticket.py. The
    // qualification runner has already checked both photo hashes and entered the
    // fixture's facts. Keep the real review and exercise the customer's choices.
    const printed = new Map([
        ['citation_number', [values.citation_number, `TICKET NUMBER: ${values.citation_number}`]],
        ['issuer_name', [values.issuer_hint]],
        ['issue_date', [values.issue_date, `ISSUE DATE: ${values.issue_date}`]],
        ['violation_text', [values.violation_description, `VIOLATION: ${values.violation_description}`]],
        ['stage_text', [values.stage, `STAGE: ${values.stage}`]],
    ]);
    const absent = new Set(['issued_city', 'issued_state']);
    const expected = new Map();
    for (const { field, comparison, visible_text: visibleText } of reviewFields) {
        if (comparison === 'match') continue;
        assert(!expected.has(field), 'Duplicate fictional ticket discrepancy.');
        if (comparison === 'not_shown' && absent.has(field) && visibleText === null) {
            expected.set(field, 'ABSENCE_ACKNOWLEDGED');
        } else if (comparison === 'conflict' && typeof visibleText === 'string' && printed.get(field)?.includes(visibleText)) {
            expected.set(field, 'CONFIRMED_VALUE_STANDS');
        } else {
            assert.fail('Unexpected discrepancy requires fixture review.');
        }
    }

    const selections = [];
    for (const select of await page.locator('select[id^=resolve-]').all()) {
        const field = (await select.getAttribute('id')).slice('resolve-'.length);
        const choice = expected.get(field);
        const options = await select.locator('option').evaluateAll(nodes => nodes.map(node => node.value).filter(Boolean));
        assert(choice, 'Unexpected comparison choice in the browser.');
        assert.deepEqual(options, [choice], 'The browser must offer the exact discrepancy resolution.');
        selections.push([select, choice]);
        expected.delete(field);
    }
    assert.equal(expected.size, 0, 'The browser must display every discrepancy before confirmation.');
    for (const [select, choice] of selections) {
        await select.selectOption(choice);
    }
}

module.exports = { enterSaugusFacts, resolveSaugusReview };
