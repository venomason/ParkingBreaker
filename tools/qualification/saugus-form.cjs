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

module.exports = enterSaugusFacts;
