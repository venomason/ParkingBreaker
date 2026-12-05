# The Letter That Already Existed

*Inside ParkingBreaker, from the first ticket photograph to the last safe moment to charge a card*

An engineering field report · Evidence through December 5, 2026, Pacific

## The machine dies between two sentences

On November 26, the mail provider accepted a letter. A moment later, the ParkingBreaker worker died. It had written down what it intended to send. It had yet to write down what happened.

When engineers inspected the two providers, Lob, the print-and-mail service, had one test letter. Stripe, the payment processor, had one authorization for $29.99. The entire amount was still available to capture. The amount collected was zero. The application’s missing line of history lay precisely between those facts. Restarting the worker and asking it to “try again” sounded reasonable. So did marking the case complete. Either choice, made on the database evidence alone, would have been a guess at somebody else’s expense.

The engineers had arranged the interruption on a private Google VM. No driver paid and no paper entered the mail. They chose that exact instant because a successful first attempt with a lost acknowledgment is harder to handle than a clean failure. The letter can exist even when the screen has nothing reassuring to say.

To understand how ParkingBreaker found that letter again, it helps to follow a ticket in the other direction, starting in a driver’s hand. The driver in the following pages is illustrative. The incidents are separate, dated rehearsals. The first paid offer under review is narrow enough to describe in one breath. An eligible registered owner in Saugus, Massachusetts, supplies an account in their own words, approves the exact packet and envelope, and hires ParkingBreaker to send a first-level contest by Certified Mail. The town decides the appeal. The engineering problem is everything the service takes responsibility for on the way there.

[November 26 crash and provider readbacks](verification/paid-recovery-2026-11-26.json) · [One-order offer and release decision](BETA-READINESS.md#one-order-release-decision)

## What did the paper actually say?

Imagine the driver setting a ticket under the kitchen light and photographing both sides. The front names the accusation. The back may carry the most consequential small print on either page. ParkingBreaker ties a reading to the particular photographs it received. Replace the back while keeping the front and an earlier reading can no longer speak for the pair. A hash is useful here in the plainest sense. It lets the system recognize the same bytes again.

There are two accounts of those photographs. One records what the vision system literally read. The other records the facts the customer chose to adopt after comparison. Keeping both costs an extra interaction and some storage. It also means a driver can correct a plate without making the record say that Gemini saw the correction on the paper. A letter O and a zero remain different characters. An edit invalidates the earlier confirmation. Otherwise the software could hold a perfectly good approval for a version of the ticket the driver has just disowned.

On December 3 a private Google rehearsal reached this distinction in practice. Extraction and review both completed. The fictional Saugus ticket produced five discrepancies and two fields with no separately printed answer. Four discrepancies were almost comically literal. A reading contained the value while the comparison saw its printed label as well. One discrepancy mattered. The issuer reading omitted the trailing state. The browser rehearsal stopped before confirmation. The durable counts were zero intakes, zero payment operations and zero mail attempts.

The local follow-up offers a particularly good example of engineering judgment. For four recognized labels the code could establish that the value underneath was exactly the same. That reduced seven customer choices to three. The full printed lines survived, along with the issuer question, the two absent fields and the driver’s final acknowledgment. A general “close enough” rule could have made the screen quieter still. It would also have made it much harder to explain who chose the value on the envelope.

[Photo intake and confirmation](../backend/src/parkingbreaker/ticket_intake_service.py) · [OCR routing and provenance](OCR-ROUTING.md) · [December 3 comparison and local follow-up](verification/saugus-comparison-2026-12-03.json)

## The address on the paper has a job

A ticket can carry an excellent address for sending a check. The same address can be a terrible place to send an appeal. A ZIP code passes validation in both cases. A checksum of a downloaded town page will also come out exactly right even if the page is about payments. ParkingBreaker has to establish what an office *does*.

The research path starts with the issuer and the filing stage. Brave Search can turn up candidate sources. The federal .gov registry helps establish which government owns a domain. Official municipal pages and forms supply the passages from which Gemini proposes structured findings. The application checks whether the cited text is present and whether it supports the particular decision being made. The source bytes, the words selected and the purpose assigned to those words answer three different questions. Keeping them distinct is what makes a later review possible. The ticket back contributes printed instructions and can expose a conflict. It cannot, by itself, turn a payment box into a verified contest destination.

Municipal websites complicate the job in a useful way. A town may send residents to another domain to do official business. ParkingBreaker can follow an authenticated government source that delegates a specific contest route. Trusting the whole vendor would be simpler. The very same vendor can collect payments for another town or host several unrelated procedures. A link from the right government office, with the right purpose, narrows the authority to what that office actually delegated.

The cost of this choice is real. Extracting precise supporting passages is slower and more failure-prone than looking up a city in a table. Municipal pages change. On the reviewed path, filing research runs within the intake request. A dropped mobile connection can leave the driver without the result on screen. A durable background job that a returning browser could rejoin remained a design proposal. The code permits reuse under bounded conditions and checks citations against freshly fetched sources on its cross-case reuse path. A customer clicking approval cannot renew a source’s 24-hour freshness window. A route monitor can flag changes to enrolled routes. None of those mechanisms can answer whether *this* driver owns *this* car or whether today leaves enough time to mail. Those facts have to meet again on each case.

[Research and reuse conditions](../backend/src/parkingbreaker/research/run.py) · [Official delegation](../backend/src/parkingbreaker/research/delegation.py) · [Ticket and source conflicts](../backend/src/parkingbreaker/research/resolution.py) · [Route monitoring](../backend/src/parkingbreaker/route_monitor.py)

## Three drivers, one town

Give three drivers the same Saugus citation on the same morning. The first is the registered owner and has filed nothing. The second borrowed the car and has no letter from its owner. The third is the owner but sent a short appeal through the town’s website last night. A city profile could return the same address and deadline to all three. Only the first is a candidate for the opening offer.

Saugus explains why. Its first-level instructions direct a written challenge and ticket copy to the Parking Hearings Officer at 298 Central Street, Suite 5. The town lists that street address for payments too. The words naming the officer do real work. The written appeal must **arrive** within 21 days of issue. The town’s appeal form calls for a permission letter when someone else owns the vehicle. When a person files online and in writing, the town considers the first appeal it receives. An immaculate letter posted tomorrow cannot make last night’s online filing disappear. [Town parking FAQ](https://www.saugus-ma.gov/m/faq?cat=21) · [Town appeal form](https://www.saugus-ma.gov/DocumentCenter/View/1497)

The three drivers expose three different responsibilities. For the first, the system still has to establish enclosures, the correct office and a feasible mailing date. For the second, the missing permission letter stops the offer before a card hold. For the third, the shipping candidate asks directly about prior submission. A yes or an uncertain answer saves a specific refusal. A no permits the remaining checks to continue. The software has no access to the driver’s memory of last night. Asking one intelligible question is the most reliable implementation available.

Time gets its own treatment. A municipal receipt deadline and the last safe day to send a letter are different dates. The service accounts for mailing time, holidays and printer closures, then checks feasibility during research, when the packet is frozen, and again before mail creation. A driver can leave a draft open over a weekend. The facts in the PDF may still be correct on Monday while the offer to mail it has quietly expired.

Engineers tested the prior-filing safeguard in both directions. The new writer saved the two distinct refusals. An older fallback build opened copies of that database and still refused authorization for both. That second test matters on the night of a rollback. From the driver’s perspective, “I already filed” should have exactly the same consequence after the operator switches software.

[Prior-filing decisions and rollback checks](verification/saugus-prior-filing-2026-12-04.json) · [Filing requirements](../backend/src/parkingbreaker/research/fulfilment.py) · [Release safeguards and safe-send checks](BETA-READINESS.md)

## What the driver signs off on

Suppose the first driver qualifies. They know why they parked there, what they saw and which details they can stand behind. The service helps prepare their account. The drafter attaches a source to each sentence, either an exact span of the driver’s notes or a named ticket field. A separate proofreading pass can inspect those references and flag unsupported language. If the model adds that a sign was hidden, the reviewer has somewhere concrete to look for who said so. A plausible legal argument generated to make the letter sound more impressive would leave the driver approving a claim whose origin they might never recognize. The narrower clerical role gives both parties a clearer division of labor. The customer owns the account. ParkingBreaker owns the fidelity of the document and the verified mailing work it offers.

The packet has two surfaces worth reviewing. Inside is a US Letter PDF containing the customer’s approved material and the required copies. Outside is an envelope with a destination and a return address. A correct explanation inside a wrongly addressed envelope is still a failed service. ParkingBreaker binds approval to both with SHA-256 fingerprints. A subsequent change to the document or addressing breaks the match. This costs the customer another look when a meaningful detail changes. It also gives an operator a concrete answer to “Which version did you send?”

A separate print-only sandbox sample shows why the review extends past the application’s preview. Three source pages went to Lob. The downloadable provider proof had five. In order, the reviewers saw the Certified Mail barcode and addresses, a reverse page with production marks, the letter, the citation front and the citation back. They visually inspected all five US Letter pages and checked eleven citation fields in the rendered images. The provider’s page-count field was empty. Opening the actual PDF supplied an answer that reading the API field could never have supplied.

That extra inspection puts the choice to preserve the ticket photographs in perspective. Shrinking two sides onto one page might save a sheet. It might also make the smallest citation number the hardest thing in the packet to read. The digital proof lets an engineer inspect the composition. A funded physical sample is still necessary to judge ink, handling and postal acceptance. The November sample incurred zero postage.

[Packet construction](../backend/src/parkingbreaker/appeal/packet.py) · [Sentence sources](../backend/src/parkingbreaker/appeal/drafting.py) · [Proofreading rules](../backend/src/parkingbreaker/appeal/proofread.py) · [Print-only sample and page-by-page inspection](verification/paid-recovery-2026-11-26.json)

## The last safe moment to charge

Return to the $29.99. At the instant the worker died, the cardholder’s available balance could be affected by a hold even though the business had received zero. No authorization, a capturable hold, a released hold and a captured charge have different consequences at the bank. Each requires different words on the customer’s screen. Calling all four “payment processed” would make a concise dashboard and an impossible support conversation.

Under the candidate’s terms, the usual evidence for charging is the first qualifying USPS scan showing the letter in the mail. The difficult case comes near the end of the card hold. The service may already have incurred a mailing obligation while no qualifying scan has arrived. The fallback requires a fresh lookup from the mailing provider for the exact approved letter. Its PDF must be prepared, the scheduled processing time must have passed, and the letter must show no failure, deletion or cancellation. The charge decision keeps the lookup evidence. A scheduled time alone says nothing conclusive about physical handoff. The terms tell the customer that in plain language.

That trade-off explains why switching postage products would reach all the way into checkout. A less expensive service with different tracking events would change the evidence available at the moment of capture. The service would need to revisit what triggers payment, what support can substantiate and what the customer was told before authorizing the hold. Postage is part of the product agreement as well as a line on the cost sheet.

This distinction reaches the accounts, too. The ledger counts revenue at capture. If a processor fee or postage bill is missing, the amount stays pending. A missing invoice therefore cannot quietly turn an order into a more profitable one on the founder’s dashboard.

The promise continues after capture. If the system verifies that a charged letter was never mailed, the remedy is an automatic full refund of the original charge. A destination ParkingBreaker verified that proves wrong also calls for a full refund. The agency ruling against a correctly submitted appeal is a different outcome. A useful receipt gives support enough detail to distinguish those cases without asking an anxious driver to reconstruct the company’s own work.

[Customer-facing charge and refund terms](../web/lib/legal.ts) · [Decision-time provider evidence](../backend/src/parkingbreaker/paid_capture_evidence.py) · [Money ledger](../backend/src/parkingbreaker/ledger.py) · [Customer choices and responsibility](CUSTOMER-CHOICE-RULES.md)

## How they found the letter

Here is what the dead worker left behind on November 26. The application had saved the intended operation and an identity by which that operation could be found again. It had also preserved the approved packet. The local success record was missing. That asymmetry was deliberate. Stripe and Lob cannot participate in the application’s SQLite transaction. The software can commit its intention before a network call and record the observed outcome afterward. It must be prepared to live for a while in the gap.

ParkingBreaker keeps its durable operating record on persistent storage and lets only one submission coordinator at a time hold a lock on the data directory. If that process dies, Linux releases its lock. A replacement can take ownership without having to guess whether its predecessor is still sending. Important state changes and the history that explains them can commit together. A browser may disappear and a worker may restart while this record survives. Network calls happen outside the write transaction. This keeps a slow provider from holding the database open and forces the implementation to deal explicitly with an external action whose answer might never arrive.

On restart, the worker recovered the original Lob letter. A provider readback still showed one letter and the same uncaptured authorization. Engineers then advanced the **application clock** to exercise the near-expiry branch. The sandbox ended with one letter, one capture of $29.99 and no remaining capturable amount. The recovered packet hash matched. Later, from an encrypted copy taken before the local letter ID had been recorded, an independent workstation could look up the same original objects. The restored database stayed in quarantine. Giving a restored copy automatic permission to send mail would risk letting yesterday’s backup repeat an action the outside world completed today.

A separate November 27 rehearsal addressed the return trip. Genuine signed Stripe and Lob test callbacks reached a locally seeded order after the Google rehearsal had been dismantled. Replaying them left one durable event per provider. Changing the signed body caused rejection. That exercise established how the system handles repeated and altered notifications on the same test order. The November 26 drill established recovery on the private VM. Keeping those receipts separate leaves the full hosted journey available as a meaningful release test.

[Submission ownership and transaction store](../backend/src/parkingbreaker/transaction_store.py) · [November 26 recovery and quarantined backup](verification/paid-recovery-2026-11-26.json) · [November 27 signed callbacks and replay](verification/launch-qualification-2026-11-27.json)

## Who gets the only paid slot?

In a November 29 local test, a verified ticket from a different issuer took the only available paid slot. The counter had done its job perfectly. It had admitted exactly one. The operator, meanwhile, had authorized a particular Saugus case. All the care in the eligibility checks could still have produced the wrong first customer.

The fix bound admission to the selected intake as well as to the numerical cap. A signed follow-up passed that control locally. The project kept a separate switch for accepting new business. An operator can close new paid authorizations while callbacks, refunds and reconciliation for an admitted order continue. Imagine learning that a route is suspect ten seconds after a driver approves a packet. You want a switch that stops the next promise while leaving the existing driver someone to answer the phone.

That operator needs a record of which build ran, where the journey stopped and what happened at the providers. A browser event saying the customer reached the final screen can help reconstruct a confusing experience. It cannot settle the question of whether Stripe collected money. Durable case events and the provider ledger answer that question. The division also limits what an operator needs to see. Redacted diagnostics can point to a failed stage without copying ticket photographs or secret access links into an alert.

Some of the most consequential privacy decisions sit outside the code. The candidate describes 15-minute access links. The public preview still described 24 hours at the recorded disclosure check. Ticket retention and handling of the pricing cookie when a visitor requests privacy still needed an owner decision. A short-lived credential protects access in practice. Publishing the correct lifetime lets the driver know when to expect protection and when to ask for a fresh link.

[Selected-intake test and follow-up](verification/saugus-filing-output-2026-11-28.json) · [Operating controls](operations/service-mode.md) · [Telemetry boundaries](TELEMETRY-FOUNDATION.md) · [Public and candidate disclosures](BETA-READINESS.md#one-order-release-decision)

## Thirteen seconds in December

On December 4 at 8:26:28 p.m. Pacific, the private gateway returned 502 for both health and privacy. Two seconds later the privacy page loaded, while the health route returned 500. At 8:26:41, the API, the web layer and the gateway all returned healthy responses. Thirteen seconds had produced three defensible answers to “Is the site up?” A driver could read a policy during part of that interval and still have been unable to use the service.

The site has three places an operator can ask for evidence. A TLS gateway receives the secure request, a Next.js frontend serves the site, and a private API reports the backend’s revision and mode. Checking each helped identify the interval when a page could render before the backend was ready.

The health rehearsal also caught an error in its own instruments. The runner finished cleanup and exited with an error. Four database queries had returned empty lists. The verifier had compared them with the integer zero. Engineers checked the sealed original observations using a corrected verifier. The private HTTPS and privacy checks passed on build `00913b0`. The run submitted zero tickets. An independent reader of the receipt can accept both conclusions without having to trust somebody’s recollection of a green screen.

The December 4 release record kept public paid capacity at zero. Shipping candidate `7392bcf` had passed 15,005 backend tests and three browser campaigns using simulated providers. Its remaining private gate was specific. One eligible Saugus order had to travel from the two photographs through approval, an interrupted sandbox mailing, recovery and signed callbacks on that same build. A non-owner without permission had to stop before authorization. Physical mail, hosted phone checks, received access email, standing recovery, a human outage acknowledgment and the owner’s funded sign-off carried their own evidence requirements.

The November worker eventually answered the question its death had left behind. There was one letter. The December record left a different question open. Could the shipping system make that same promise to a driver holding a real ticket? The decision to wait is intelligible because the engineering made the distance between those two answers visible.

[December 4 timed observations and verifier correction](verification/saugus-hosted-health-2026-12-04.json) · [Telemetry and diagnostic boundaries](TELEMETRY-FOUNDATION.md) · [Paid-release decision and remaining evidence](BETA-READINESS.md#one-order-release-decision)

## The line on the envelope

On December 5 a fictional driver got one step further. At 18:05:40 UTC, the driver confirmed the two ticket photos on the private Google site. The software found Saugus’s FAQ and appeal form. It read the 21-day receipt deadline and the instruction to include a ticket copy. Then, at 18:07:41, it stopped. Nobody’s card had been authorized.

Imagine addressing the envelope by hand. On one line you might write “Town of Saugus, Parking Hearings Officer.” Or you might write “Town of Saugus” and put “Parking Hearings Officer” on the attention line below. Two readings of the same FAQ produced those two layouts. They agreed on 298 Central Street, Suite 5, down to the last digit of the ZIP code. The filing code compared the fields exactly and reported a conflict. To the driver, the difference between the two layouts cost the offer. To the engineer, simply ignoring the attention line would sacrifice the very distinction that keeps an appeal out of a payment office.

One detail made investigating the refusal harder than it should have been. The rehearsal saved both addresses, their source fingerprints and the customer’s decision, but its temporary database was removed before anyone saved the full research record. The original bytes could no longer be recovered. The revised rehearsal supervisor checks the case, the two fictional photos and the record’s hash before saving an owner-readable copy outside Git. Its offline tests also cover what happens if that last copy fails. The customer’s refusal survives, and cleanup still runs.

The November record ends with one recovered test letter. The December record ends with zero authorizations and zero mail attempts. A driver reading the November receipt could ask, “Did you send it twice?” A driver reading the December receipt could ask, “Did you charge me when you couldn’t verify where to send it?” In each case the answer is there in the record. [December 5 filing decision, teardown and evidence limits](verification/saugus-hosted-destination-2026-12-05.json)
