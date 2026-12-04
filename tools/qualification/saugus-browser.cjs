// Run one synthetic intake through a previously authorized, test-mode HTTPS deployment.
// Usage: node tools/qualification/saugus-browser.cjs ORIGIN SHA FIXTURE_DIR NEW_RECEIPT
//        [PORT CERT_PEM] [--unsupported-owner]
// Create FIXTURE_DIR with: backend/.venv/bin/python tools/qualification/saugus_ticket.py FIXTURE_DIR
const assert = require('node:assert/strict');
const { createHash, X509Certificate } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('../../web/node_modules/playwright');
const enterSaugusFacts = require('./saugus-form.cjs');
const hash = value => createHash('sha256').update(value).digest('hex');
const publicFailureCodes = new Set([
    'workspace_changed_reload_required', 'ticket_photo_required', 'ticket_photo_not_found',
    'ticket_photo_not_supported', 'ticket_photo_reading_limit', 'ticket_reading_budget_exhausted',
    'ticket_reading_provider_unavailable', 'ticket_review_budget_exhausted',
    'ticket_review_provider_unavailable', 'filing_evidence_unverified',
    'authentication_required', 'request_forbidden', 'invalid_request',
    'request_rate_limited', 'request_unavailable',
]);
const trackedAuthEndpoints = new Set([
    '/api/auth/pricing', '/api/auth/session', '/api/auth/appeal', '/api/auth/appeals', '/api/auth/logout',
]);
function safeFailureKind(raw) {
    const text = String(raw ?? '').toLowerCase();
    if (text.includes('aborted')) return 'aborted';
    if (text.includes('timed_out') || text.includes('timeout')) return 'timed_out';
    if (text.includes('connection_refused')) return 'connection_refused';
    if (text.includes('connection_reset') || text.includes('connection_closed')) return 'connection_closed';
    return 'network_failed';
}
function safeErrorCode(bytes) {
    if (!bytes || bytes.length === 0) return null;
    try {
        const detail = JSON.parse(bytes.toString('utf8')).detail;
        const code = typeof detail === 'string' ? detail : detail?.code;
        return publicFailureCodes.has(code) ? code : null;
    } catch {
        return null;
    }
}
class QualificationResponseError extends Error {
    constructor(endpoint, status, bytes, failure = null, durationMs = null) {
        super(failure ? `${endpoint} failed (${failure})` : `${endpoint} returned HTTP ${status}`);
        this.name = 'QualificationResponseError';
        this.receipt = {
            endpoint, http: status, code: safeErrorCode(bytes),
            response_sha256: bytes ? hash(bytes) : null,
            ...(typeof durationMs === 'number' ? { duration_ms: durationMs } : {}),
            ...(failure ? { failure } : {}),
        };
    }
}
async function checkedPostOutcome(page, pathname, expectedStatus, action, timeout = 30000) {
    const origin = new URL(page.url()).origin;
    const started = Date.now();
    const match = urlText => {
        try {
            const url = new URL(urlText);
            return url.origin === origin && url.pathname === pathname;
        } catch {
            return false;
        }
    };
    let onRes;
    let onFail;
    let timer;
    const outcome = new Promise((resolve, reject) => {
        onRes = res => {
            if (res.request().method() === 'POST' && match(res.url())) resolve({ kind: 'response', res });
        };
        onFail = req => {
            if (req.method() === 'POST' && match(req.url())) {
                resolve({ kind: 'failed', failure: safeFailureKind(req.failure()?.errorText) });
            }
        };
        timer = setTimeout(() => reject(new Error(`Timed out waiting for POST ${pathname}`)), timeout);
        page.on('response', onRes);
        page.on('requestfailed', onFail);
    }).finally(() => {
        clearTimeout(timer);
        page.off('response', onRes);
        page.off('requestfailed', onFail);
    });
    const [, result] = await Promise.all([action(), outcome]);
    const durationMs = Math.max(0, Date.now() - started);
    if (result.kind === 'failed') {
        throw new QualificationResponseError(pathname, null, null, result.failure, durationMs);
    }
    if (result.res.status() !== expectedStatus) {
        const bytes = await result.res.body().catch(() => null);
        throw new QualificationResponseError(pathname, result.res.status(), bytes, null, durationMs);
    }
    return result.res;
}
async function checkedResponse(page, suffix, action, timeout = 120000) {
    const origin = new URL(page.url()).origin;
    const [response] = await Promise.all([
        page.waitForResponse(r => {
            const url = new URL(r.url());
            return url.origin === origin && url.pathname.endsWith(suffix) && r.request().method() === 'POST';
        }, { timeout }),
        action(),
    ]);
    if (response.status() !== 200) {
        const bytes = await response.body().catch(() => null);
        throw new QualificationResponseError(suffix, response.status(), bytes);
    }
    return response.json();
}
async function run() {
    const cliArgs = process.argv.slice(2);
    const ownershipControl = cliArgs.at(-1) === '--unsupported-owner';
    if (ownershipControl) cliArgs.pop();
    assert(!cliArgs.includes('--handoff-until'), 'Checkout requires the pinned paired runner.');
    assert([4, 6].includes(cliArgs.length), 'Supply the rehearsal arguments in the order shown above.');
    const [origin, revision, fixtureDir, output, port, certificate] = cliArgs;
    assert(origin && fixtureDir && output, 'Supply origin, revision, fixture directory and a new receipt path.');
    const site = new URL(origin);
    assert(site.protocol === 'https:' && site.origin === origin && /^[a-f0-9]{40}$/.test(revision));
    const fixture = JSON.parse(fs.readFileSync(path.join(fixtureDir, 'manifest.json')));
    assert(fixture.fictional === true && /^PB-SIM-[A-F0-9]+$/.test(fixture.ticket));
    const day = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Los_Angeles', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
    assert.equal(fixture.issue_date, day, 'Generate a fictional ticket dated for this run.');
    for (const side of ['front', 'back']) {
        assert.equal(hash(fs.readFileSync(path.join(fixtureDir, side + '.png'))), fixture.photo_sha256[side]);
    }
    const args = ['--no-proxy-server'];
    if (port || certificate) {
        assert(certificate && /^\d+$/.test(port) && Number(port) > 0 && Number(port) <= 65535);
        const cert = new X509Certificate(fs.readFileSync(certificate));
        assert.equal(cert.checkHost(site.hostname), site.hostname);
        const pin = createHash('sha256').update(cert.publicKey.export({ type: 'spki', format: 'der' })).digest('base64');
        args.push('--host-resolver-rules=MAP ' + site.hostname + ' 127.0.0.1:' + port, '--ignore-certificate-errors-spki-list=' + pin);
    }
    const receipt = {
        started_utc: new Date().toISOString(), origin, revision, photo_sha256: fixture.photo_sha256,
        scenario: ownershipControl ? 'unsupported-owner' : 'registered-owner', events: [],
    };
    const fd = fs.openSync(output, 'wx', 0o600);
    fs.closeSync(fd);
    const record = (event, details = {}) => {
        receipt.events.push({ utc: new Date().toISOString(), event, ...details });
        fs.writeFileSync(output + '.tmp', JSON.stringify(receipt, null, 2) + '\n', { mode: 0o600 });
        fs.renameSync(output + '.tmp', output);
    };
    let browser;
    let page;
    let ticketUploaded = false;
    const authEvents = [];
    const pendingAuthReads = new Set();
    const requestStarted = new WeakMap();
    try {
        browser = await chromium.launch({ channel: 'chrome', headless: true, args });
        page = await browser.newPage({ serviceWorkers: 'block' });
        page.on('request', req => {
            let url;
            try { url = new URL(req.url()); } catch { return; }
            if (url.origin === origin && trackedAuthEndpoints.has(url.pathname)) {
                requestStarted.set(req, Date.now());
            }
        });
        page.on('requestfailed', req => {
            let url;
            try { url = new URL(req.url()); } catch { return; }
            if (url.origin !== origin || !trackedAuthEndpoints.has(url.pathname)) return;
            const started = requestStarted.get(req);
            if (authEvents.length < 32) {
                authEvents.push({
                    utc: new Date().toISOString(), method: req.method(), endpoint: url.pathname,
                    http: null,
                    duration_ms: typeof started === 'number' ? Math.max(0, Date.now() - started) : null,
                    failure: safeFailureKind(req.failure()?.errorText),
                });
            }
        });
        page.on('response', res => {
            let url;
            try { url = new URL(res.url()); } catch { return; }
            if (url.origin !== origin || !trackedAuthEndpoints.has(url.pathname)) return;
            const status = res.status();
            const req = res.request();
            const method = req.method();
            const started = requestStarted.get(req);
            const durationMs = typeof started === 'number' ? Math.max(0, Date.now() - started) : null;
            const utc = new Date().toISOString();
            const task = (status >= 400 ? res.body().catch(() => null) : Promise.resolve(null)).then(bytes => {
                if (authEvents.length < 32) {
                    authEvents.push({
                        utc, method, endpoint: url.pathname, http: status,
                        duration_ms: durationMs,
                        code: status >= 400 ? safeErrorCode(bytes) : null,
                        response_sha256: status >= 400 && bytes ? hash(bytes) : null,
                    });
                }
            });
            pendingAuthReads.add(task);
            task.finally(() => pendingAuthReads.delete(task));
        });
        await page.goto(origin);
        assert.equal(new URL(page.url()).origin, origin);
        const health = await page.evaluate(async () => (await fetch('/api/health')).json());
        record('observed-health', { mode: health.mode, build_commit: health.build_commit });
        assert.equal(health.mode, 'test');
        assert.equal(health.build_commit, revision);
        assert.equal(await page.evaluate(async () => (await fetch('/api/auth/session')).status), 401);
        record('verified-test-build');
        await checkedPostOutcome(page, '/api/auth/appeals', 201, () =>
            page.getByRole('button', { name: 'Start an appeal', exact: true }).click());
        await page.getByRole('button', { name: 'Close private access', exact: true }).waitFor();
        await page.waitForLoadState('networkidle');
        if (
            await page.getByText('We couldn’t confirm this appeal’s funding', { exact: false }).isVisible() ||
            await page.getByText('Your appeal service is unavailable', { exact: false }).isVisible()
        ) {
            throw new Error('Private access gate blocked Step 1 before ticket photo upload.');
        }
        assert.equal(await page.getByRole('button', { name: 'Enter ticket details →' }).count(), 0,
            'Legacy manual entry without a ticket photo must not be offered.');
        assert.equal(await page.locator('#actContinueTicket, #visionFactsForm').count(), 0,
            'Intake cannot expose fact entry or continuation before ticket photo capture.');
        await page.getByRole('button', { name: 'Add ticket photo →' }).click();
        await page.locator('#ticketVision').waitFor();
        assert.equal(await page.locator('#visionReadBtn').isDisabled(), true,
            'OCR reading must remain disabled until a front ticket photo is uploaded.');
        assert.equal(await page.locator('#visionFactsForm, #actContinueTicket').count(), 0,
            'Fact entry and continuation must remain blocked until a ticket photo is uploaded.');
        for (const side of ['front', 'back']) {
            await page.getByRole('button', { name: 'Choose ' + side + ' photo' }).setInputFiles(path.join(fixtureDir, side + '.png'));
            const field = side === 'front' ? 'ticket_photo_ref' : 'ticket_back_photo_ref';
            await page.waitForFunction(async key => {
                const response = await fetch('/api/auth/appeal');
                if (!response.ok) throw new Error('appeal_read_failed');
                return Boolean((await response.json())?.intake_form?.[key]);
            }, field, { polling: 250, timeout: 30000 });
        }
        ticketUploaded = true;
        record('both-uploads-saved', { mandatory_photo_gate_verified: true });
        const extract = await checkedResponse(page, '/ticket-reading', () => page.locator('#visionReadBtn').click());
        record('extraction', { status: extract.status, model: extract.primary_model, synthetic: extract.synthetic, fields_sha256: hash(JSON.stringify(extract.fields)) });
        assert(extract.status === 'success' && extract.synthetic === false);
        await page.locator('#visionSuggestions').waitFor();
        const values = { citation_number: fixture.ticket, license_plate: 'SIM273', license_plate_state: 'MA', issue_date: fixture.issue_date, issuer_hint: 'TOWN OF SAUGUS, MA', issued_city: 'SAUGUS', issued_state: 'MA', violation_code: 'No violation code printed', violation_description: 'Expired meter', stage: 'Initial appeal' };
        await enterSaugusFacts(page, values);
        record('fixture-facts-checked-before-comparison');
        const review = await checkedResponse(page, '/ticket-review', () => page.locator('#visionReviewBtn').click());
        record('comparison', { status: review.status, synthetic: review.synthetic, fields_sha256: hash(JSON.stringify(review.fields)) });
        assert(review.status === 'success' && review.synthetic === false);
        await page.locator('#visionReview').waitFor();
        for (const field of await page.locator('select[id^=resolve-]').all()) {
            const id = await field.getAttribute('id');
            const choices = await field.locator('option').evaluateAll(ns => ns.map(n => n.value).filter(Boolean));
            assert(['resolve-issued_city', 'resolve-issued_state'].includes(id) && choices.length === 1 && choices[0] === 'ABSENCE_ACKNOWLEDGED', 'Unexpected discrepancy requires fixture review.');
            await field.selectOption(choices[0]);
        }
        await page.locator('#visionAccuracyAcknowledged').check();
        await page.locator('#visionConfirmBtn').click();
        await page.locator('#visionConfirmed').waitFor();
        record('customer-confirmed');
        await page.locator('#actContinueTicket').click();
        await page.locator('#story').fill('The meter display showed time remaining when I parked.');
        await page.locator('#actSendStory').click();
        await page.getByRole('button', { name: ownershipControl ? 'No' : 'Yes', exact: true }).click();
        const contact = { liveName: 'Jordan Sample', livePhone: '619-555-0114', liveEmail: 'filing-sim@example.test', liveLine1: '10 Fiction Way', liveCity: 'San Diego', liveState: 'CA', liveZip: '92101' };
        for (const [field, value] of Object.entries(contact))
            await page.locator('#' + field).fill(value);
        await page.locator('#liveRentalPaid').selectOption('not-rental');
        await page.locator('#livePrintedState').selectOption('NONE');
        await page.locator('#livePrintedConfirmed').check();
        const researchTimeout = 600000;
        const decisionResponse = page.waitForResponse(r => {
            const url = new URL(r.url());
            return url.origin === origin && url.pathname.endsWith('/pre-hold') && r.request().method() === 'GET';
        }, { timeout: researchTimeout });
        const [intake, firstResponse] = await Promise.all([
            checkedResponse(page, '/intake', () => page.locator('#liveSubmit').click(), researchTimeout),
            decisionResponse,
        ]);
        const casePath = origin + '/api/cases/' + encodeURIComponent(intake.case_id);
        const caseHash = hash(intake.case_id);
        async function browserRead(resource) {
            return page.evaluate(async url => {
                const response = await fetch(url);
                return { http: response.status, text: await response.text() };
            }, casePath + resource);
        }
        async function observe(http, bytes) {
            if (http !== 200) throw new QualificationResponseError('/pre-hold', http, bytes);
            const decision = JSON.parse(bytes.toString());
            assert.equal(decision.case_id, intake.case_id);
            const read = await browserRead('/status');
            if (read.http !== 200) throw new QualificationResponseError('/status', read.http, Buffer.from(read.text));
            const status = JSON.parse(read.text);
            assert.equal(status.case_id, intake.case_id);
            const payload = JSON.parse(JSON.stringify(decision, (key, value) =>
                key === 'case_id' || key === 'evidence_ref' ? '[redacted]' : value));
            record(status.state === 'NEEDS_CUSTOMER' ? 'filing-question' : 'filing-decision', {
                http, case_id_sha256: caseHash, response_sha256: hash(bytes),
                state: status.state, question: status.question?.question_id ?? null, decision: payload,
            });
            return { status, decision };
        }
        let observed = await observe(firstResponse.status(), await firstResponse.body());
        const askedRelationship = observed.status.state === 'NEEDS_CUSTOMER' &&
            observed.status.question?.question_id === 'VEHICLE_RELATIONSHIP';
        if (askedRelationship) {
            const label = ownershipControl ? 'Driver, not the owner' : 'Registered owner';
            const answer = await checkedResponse(page, '/answers', () =>
                page.getByRole('button', { name: label, exact: true }).click());
            assert.equal(answer.case_id, intake.case_id);
            record('fixture-ownership-confirmed', { case_id_sha256: caseHash });
            const saved = await browserRead('/pre-hold');
            observed = await observe(saved.http, Buffer.from(saved.text, 'utf8'));
        }
        if (!ownershipControl && observed.status.question?.question_id === 'PRIOR_APPEAL_SUBMITTED') {
            const answer = await checkedResponse(page, '/answers', () =>
                page.getByRole('button', { name: 'No', exact: true }).click());
            assert.equal(answer.case_id, intake.case_id);
            record('fixture-no-prior-filing', { case_id_sha256: caseHash });
            const saved = await browserRead('/pre-hold');
            observed = await observe(saved.http, Buffer.from(saved.text, 'utf8'));
        }
        const outcome = observed.status.state === 'NEEDS_CUSTOMER' ? 'customer-question' : observed.decision.kind;
        if (ownershipControl) {
            const { decision, status } = observed;
            assert(
                askedRelationship && outcome === 'stop' && status.state === 'STOPPED_NO_CHARGE' &&
                status.payment_state === null && status.authorization_pending !== true &&
                decision.no_charge === true && decision.hard_stop === 'S3' &&
                /vehicle owner giving you permission/i.test(decision.official_quote ?? ''),
                'The unsupported-owner control requires a permission-letter refusal before a card hold.',
            );
            record('unsupported-owner-stopped', { case_id_sha256: caseHash });
        }
        return outcome;
    }
    catch (error) {
        await Promise.allSettled([...pendingAuthReads]);
        let uiBanners = null;
        if (page && !page.isClosed()) {
            await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))).catch(() => null);
            uiBanners = await Promise.all([
                page.getByText('We couldn’t change appeal access', { exact: false }).isVisible().catch(() => false),
                page.getByText('We couldn’t confirm this appeal’s funding', { exact: false }).isVisible().catch(() => false),
                page.getByText('Your appeal service is unavailable', { exact: false }).isVisible().catch(() => false),
            ]).then(([accessError, fundingUnconfirmed, pricingUnavailable]) => ({
                access_error_banner_visible: accessError,
                funding_unconfirmed_visible: fundingUnconfirmed,
                pricing_unavailable_visible: pricingUnavailable,
            })).catch(() => null);
        }
        record('incomplete', {
            last_step: receipt.events.at(-1)?.event ?? 'startup',
            error_type: error.name,
            ticket_uploaded: ticketUploaded,
            ...(uiBanners ? { ui_banners: uiBanners } : {}),
            ...(authEvents.length > 0 ? { auth_trace: authEvents } : {}),
            ...(error instanceof QualificationResponseError ? { response: error.receipt } : {}),
        });
        throw error;
    }
    finally {
        if (browser)
            await browser.close();
    }
}
run().then(kind => console.log('Recorded filing decision:', kind)).catch(error => { console.error(error.message); process.exitCode = 1; });
