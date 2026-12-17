"""Original verbal, judgement, interview, and assessment-centre material."""


VERBAL_BANK = [
    {"id": "v01", "passage": "A graduate recruitment pilot began on 1 May in three departments. The review will compare completion rates with the previous year's process. A decision on expansion is expected in September.", "statement": "The pilot is already running in every department.", "answer": "False", "explanation": "The passage says the pilot began in three departments, not every department."},
    {"id": "v02", "passage": "A graduate recruitment pilot began on 1 May in three departments. The review will compare completion rates with the previous year's process. A decision on expansion is expected in September.", "statement": "The review will compare completion rates with the previous year's process.", "answer": "True", "explanation": "That comparison is stated directly."},
    {"id": "v03", "passage": "A grant team aims to check complete applications within ten working days. Incomplete applications are returned with a list of missing documents. The team does not publish a target for the time taken by applicants to reply.", "statement": "Every grant application receives a decision within ten working days.", "answer": "False", "explanation": "The target applies to checking complete applications, not to every application or to the whole decision process."},
    {"id": "v04", "passage": "A grant team aims to check complete applications within ten working days. Incomplete applications are returned with a list of missing documents. The team does not publish a target for the time taken by applicants to reply.", "statement": "Applicants are expected to reply within ten working days when documents are missing.", "answer": "Cannot say", "explanation": "The passage says no reply-time target is published."},
    {"id": "v05", "passage": "The consultation on bus services closes on 30 June. Officials plan to publish a summary of responses in August. The council has not yet announced when it will decide whether to change the timetable.", "statement": "The council will change the timetable in August.", "answer": "Cannot say", "explanation": "August is the planned date for a response summary. No timetable decision date or outcome is given."},
    {"id": "v06", "passage": "The consultation on bus services closes on 30 June. Officials plan to publish a summary of responses in August. The council has not yet announced when it will decide whether to change the timetable.", "statement": "The consultation closes before the response summary is planned.", "answer": "True", "explanation": "30 June comes before the planned August summary."},
    {"id": "v07", "passage": "Researchers invited 2,000 households to take part in an online survey. They received 1,180 completed responses. The report describes the findings as the views of respondents and does not claim that the sample represents every household.", "statement": "More than half of the invited households responded.", "answer": "True", "explanation": "1,180 is more than half of 2,000."},
    {"id": "v08", "passage": "Researchers invited 2,000 households to take part in an online survey. They received 1,180 completed responses. The report describes the findings as the views of respondents and does not claim that the sample represents every household.", "statement": "The survey proves that most households support the proposal.", "answer": "Cannot say", "explanation": "The passage gives no support result and explicitly avoids claiming the sample represents every household."},
    {"id": "v09", "passage": "Monthly transport figures cover weekday journeys between 07:00 and 10:00. They show a 6% rise in rail journeys and a 2% fall in bus journeys compared with the same month last year. Weekend travel is excluded.", "statement": "Weekday morning rail journeys increased compared with the same month last year.", "answer": "True", "explanation": "The figures show a 6% rise for that defined group of journeys."},
    {"id": "v10", "passage": "Monthly transport figures cover weekday journeys between 07:00 and 10:00. They show a 6% rise in rail journeys and a 2% fall in bus journeys compared with the same month last year. Weekend travel is excluded.", "statement": "Bus journeys fell across the whole week.", "answer": "Cannot say", "explanation": "The figures cover weekday mornings only; weekend travel is excluded."},
    {"id": "v11", "passage": "The programme budget is £800,000. Twelve per cent is assigned to administration and the remainder to grants. The published note does not say whether staff costs sit inside administration or grants.", "statement": "The grants allocation is greater than the administration allocation.", "answer": "True", "explanation": "The remainder is 88%, which is greater than 12%."},
    {"id": "v12", "passage": "The programme budget is £800,000. Twelve per cent is assigned to administration and the remainder to grants. The published note does not say whether staff costs sit inside administration or grants.", "statement": "All programme staff costs are included in administration.", "answer": "Cannot say", "explanation": "The note does not locate staff costs in either budget line."},
    {"id": "v13", "passage": "The scheme offers three six-month rotations. Participants rank their preferred teams before joining. A placement is confirmed after a discussion between the participant and the scheme lead; preferences are considered but are not guaranteed.", "statement": "Participants are guaranteed their first-choice team.", "answer": "False", "explanation": "Preferences are considered but are explicitly not guaranteed."},
    {"id": "v14", "passage": "The scheme offers three six-month rotations. Participants rank their preferred teams before joining. A placement is confirmed after a discussion between the participant and the scheme lead; preferences are considered but are not guaranteed.", "statement": "Each rotation lasts six months.", "answer": "True", "explanation": "The passage states that each of the three rotations lasts six months."},
    {"id": "v15", "passage": "Invoices are normally paid within 30 days of approval. An invoice can be held if required evidence is missing. A finance manager may approve an exception, but exceptions are recorded separately.", "statement": "An invoice with missing evidence is always paid within 30 days.", "answer": "False", "explanation": "Missing evidence can cause an invoice to be held, so the normal period is not guaranteed."},
    {"id": "v16", "passage": "Invoices are normally paid within 30 days of approval. An invoice can be held if required evidence is missing. A finance manager may approve an exception, but exceptions are recorded separately.", "statement": "A finance manager can approve an exception to the normal payment process.", "answer": "True", "explanation": "That authority is stated directly."},
    {"id": "v17", "passage": "A council service resolved 80% of cases within five working days this quarter, compared with 75% last quarter. The number of cases received also rose, but the report does not give the two quarter totals.", "statement": "The service resolved a higher proportion of cases within five days this quarter.", "answer": "True", "explanation": "The reported proportion rose from 75% to 80%."},
    {"id": "v18", "passage": "A council service resolved 80% of cases within five working days this quarter, compared with 75% last quarter. The number of cases received also rose, but the report does not give the two quarter totals.", "statement": "The service resolved more cases within five days this quarter than last quarter.", "answer": "Cannot say", "explanation": "The proportions and direction of total cases are given, but not the actual totals needed to compare counts."},
    {"id": "v19", "passage": "A policy unit published a short evidence note after reviewing 14 studies. It excluded studies with fewer than 50 participants. The note says the evidence is mixed and recommends a further evaluation before a national decision.", "statement": "The unit reviewed 14 studies in total.", "answer": "True", "explanation": "The passage says it reviewed 14 studies."},
    {"id": "v20", "passage": "A policy unit published a short evidence note after reviewing 14 studies. It excluded studies with fewer than 50 participants. The note says the evidence is mixed and recommends a further evaluation before a national decision.", "statement": "The evidence note recommends immediate national adoption.", "answer": "False", "explanation": "It recommends further evaluation before a national decision."},
    {"id": "v21", "passage": "A supplier has delivered 42 of 50 laptops ordered. The remaining eight are due next Tuesday. Staff may borrow devices from another office until delivery, subject to availability.", "statement": "All 50 laptops have been delivered.", "answer": "False", "explanation": "Only 42 have arrived; eight remain due."},
    {"id": "v22", "passage": "A supplier has delivered 42 of 50 laptops ordered. The remaining eight are due next Tuesday. Staff may borrow devices from another office until delivery, subject to availability.", "statement": "Every member of staff who needs a device can borrow one from another office.", "answer": "Cannot say", "explanation": "Borrowing is subject to availability, and the passage gives no information about demand or stock."},
    {"id": "v23", "passage": "The regional fund received 360 bids. One quarter were invited to submit a full proposal. The panel expects to make awards to no more than 40 projects, subject to due diligence.", "statement": "At least 90 bids were invited to submit a full proposal.", "answer": "True", "explanation": "One quarter of 360 is 90."},
    {"id": "v24", "passage": "The regional fund received 360 bids. One quarter were invited to submit a full proposal. The panel expects to make awards to no more than 40 projects, subject to due diligence.", "statement": "Exactly 40 projects will receive an award.", "answer": "False", "explanation": "The panel expects no more than 40; due diligence may result in fewer."},
    {"id": "v25", "passage": "The agency's annual report counts complaints received, not individual complainants. It recorded 540 complaints this year, 10% fewer than last year. The report provides no breakdown by subject.", "statement": "The agency recorded fewer complaints this year than last year.", "answer": "True", "explanation": "A 10% fall means this year's complaint count is lower."},
    {"id": "v26", "passage": "The agency's annual report counts complaints received, not individual complainants. It recorded 540 complaints this year, 10% fewer than last year. The report provides no breakdown by subject.", "statement": "Exactly 540 people complained this year.", "answer": "False", "explanation": "The report counts complaints, not individual complainants; one person could submit more than one."},
    {"id": "v27", "passage": "A pilot used two designs for appointment reminders. Participants were allocated by clinic, not at random. Attendance was higher at clinics using text reminders, but the report cautions that clinic-level differences may explain some of the gap.", "statement": "The report proves that text reminders alone caused the higher attendance.", "answer": "False", "explanation": "The design was not randomised and the report cautions that other clinic differences may explain part of the gap."},
    {"id": "v28", "passage": "A pilot used two designs for appointment reminders. Participants were allocated by clinic, not at random. Attendance was higher at clinics using text reminders, but the report cautions that clinic-level differences may explain some of the gap.", "statement": "Attendance was higher at clinics using text reminders in the pilot.", "answer": "True", "explanation": "That comparison is reported directly."},
    {"id": "v29", "passage": "A public body has moved its advice line to a new number. The old number will play a recorded message for four weeks. The service's opening hours remain unchanged.", "statement": "The service's opening hours changed when its number changed.", "answer": "False", "explanation": "The passage explicitly says its opening hours remain unchanged."},
    {"id": "v30", "passage": "A public body has moved its advice line to a new number. The old number will play a recorded message for four weeks. The service's opening hours remain unchanged.", "statement": "The recorded message on the old number will run for a month.", "answer": "Cannot say", "explanation": "Four weeks is specified, but the passage does not define a calendar month; those periods are not always identical."},
    {"id": "v31", "passage": "The committee meets every second Thursday. Papers must reach members five working days before a meeting. The chair can agree to circulate a late paper, but members may ask for it to be deferred.", "statement": "A late paper must always be deferred.", "answer": "False", "explanation": "The chair can agree to circulate it; deferral is something members may ask for, not a requirement."},
    {"id": "v32", "passage": "The committee meets every second Thursday. Papers must reach members five working days before a meeting. The chair can agree to circulate a late paper, but members may ask for it to be deferred.", "statement": "The chair can agree to circulate a late paper.", "answer": "True", "explanation": "The passage gives the chair that discretion."},
    {"id": "v33", "passage": "A small-business loan product has a fixed interest rate for its first two years. After that, the rate follows the published base rate plus a margin. Borrowers may repay early, although an administration fee can apply.", "statement": "The product's interest rate is fixed for the full term.", "answer": "False", "explanation": "The rate follows the base rate plus a margin after the first two years."},
    {"id": "v34", "passage": "A small-business loan product has a fixed interest rate for its first two years. After that, the rate follows the published base rate plus a margin. Borrowers may repay early, although an administration fee can apply.", "statement": "Every borrower who repays early will pay an administration fee.", "answer": "Cannot say", "explanation": "A fee can apply, but the passage does not say that it always does."},
    {"id": "v35", "passage": "The evaluation uses data from 2019 to 2023. It compares participants with a matched group who did not join the programme. The authors note that matching cannot remove every difference between the groups.", "statement": "The evaluation uses five calendar years of data.", "answer": "True", "explanation": "2019, 2020, 2021, 2022 and 2023 are five calendar years."},
    {"id": "v36", "passage": "The evaluation uses data from 2019 to 2023. It compares participants with a matched group who did not join the programme. The authors note that matching cannot remove every difference between the groups.", "statement": "The matched comparison removes every possible source of bias.", "answer": "False", "explanation": "The authors explicitly say matching cannot remove every difference."},
]


def _sjt(identifier, skill, scenario, choices, best, why):
    options = []
    for key, pair in zip("ABCD", choices):
        text, rationale = pair
        options.append({"key": key, "text": text, "rationale": rationale})
    return {"id": identifier, "kind": "judgement", "skill": skill, "prompt": scenario,
            "options": options, "correct": best, "explanation": why}


JUDGEMENT_BANK = [
    _sjt("s01", "Making effective decisions", "A briefing is due today. Two sources disagree on a cost estimate, and a colleague asks you to use the lower figure so the recommendation looks affordable.", [
        ("Use the lower figure and explain the disagreement only if asked.", "This hides material uncertainty and could mislead the decision-maker."),
        ("Check both sources, state the range and assumption, then tell your lead what can be verified before the deadline.", "This tests the evidence, makes uncertainty visible and still supports a timely decision."),
        ("Remove all cost figures from the briefing without discussing the change.", "This avoids one risk but leaves the decision-maker without useful information."),
        ("Delay the briefing until every source agrees, without updating anyone.", "This may be disproportionate and leaves colleagues unable to manage the deadline."),
    ], "B", "B is strongest because it is accurate, transparent about uncertainty and proportionate to the deadline. A is misleading, C removes useful evidence and D delays without communicating."),
    _sjt("s02", "Working together", "A teammate has missed two handovers. Their work is affecting yours, but you do not know whether there is a temporary problem.", [
        ("Raise the impact privately, ask what is getting in the way and agree a practical handover plan.", "This is direct and respectful, and creates a clear next step."),
        ("Take over their tasks indefinitely so the team can move on.", "This may hide the problem and create an unsustainable workload."),
        ("Complain about them in the team chat so others know what happened.", "Public blame is unlikely to resolve the issue and can damage trust."),
        ("Wait silently and hope the next handover is on time.", "This leaves a known delivery risk unaddressed."),
    ], "A", "A is better because it addresses the impact early, seeks context and agrees a workable action. It does not assume bad intent or avoid accountability."),
    _sjt("s03", "Integrity", "You notice that a spreadsheet sent to a senior colleague contains a formula error that makes one option appear cheaper.", [
        ("Correct it quietly and leave the original version in circulation.", "A silent correction may not reach people who already saw the wrong figure."),
        ("Tell the recipient promptly, explain the impact, send a corrected version and record the change.", "This limits harm and leaves an auditable account of the correction."),
        ("Wait until the next formal review because the difference is small.", "Even a small error can affect a decision; waiting allows it to be relied on."),
        ("Ask a colleague to fix it without explaining why.", "This delegates the task but does not ensure the recipient is warned."),
    ], "B", "B is the strongest response because it is open, corrects the record and helps prevent reliance on the error."),
    _sjt("s04", "Delivering at pace", "A ministerial-style submission is due at 16:00. At 14:00 you find a missing annex that could change one paragraph but not the overall recommendation.", [
        ("Flag the gap to your lead now, check the annex owner and propose a clear caveat or revised deadline.", "This gives decision-makers options while checking the evidence."),
        ("Submit the draft as final and hope the annex is not requested.", "This conceals an unresolved evidence gap."),
        ("Rewrite the recommendation based on your best guess.", "A guess is not a safe substitute for the missing evidence."),
        ("Stop work until the annex arrives, without telling anyone.", "This makes the deadline risk worse and prevents others from helping."),
    ], "A", "A balances pace and quality: it escalates early, seeks the missing evidence and makes the uncertainty manageable."),
    _sjt("s05", "Communicating and influencing", "A stakeholder meeting is becoming tense because participants use the word 'success' to mean different things.", [
        ("Pause to ask each group what outcome they mean, then summarise the points of agreement and difference.", "This makes the disagreement specific and gives the group a shared basis for discussion."),
        ("Repeat your preferred definition more firmly.", "More forceful repetition does not resolve different assumptions."),
        ("Move to the next agenda item and leave the disagreement undocumented.", "The unresolved definition may undermine later decisions."),
        ("Choose the definition used by the most senior person without testing it.", "This may secure quick agreement but misses evidence and stakeholder concerns."),
    ], "A", "A is better because it listens, clarifies terms and helps the group make an informed decision rather than masking disagreement."),
    _sjt("s06", "Managing a quality service", "A member of the public says an online form is confusing and has submitted it twice. The queue is busy.", [
        ("Acknowledge the problem, check whether either submission is complete and explain the next step in plain language.", "This responds to the person's need while avoiding duplicate work."),
        ("Tell them to read the guidance again and move to the next person.", "This is quick but does not resolve the service failure."),
        ("Promise that both forms will be processed today.", "You cannot promise a timescale without checking capacity and the process."),
        ("Delete one submission immediately without checking its contents.", "This could remove the only complete version."),
    ], "A", "A provides a respectful, accurate response and checks the record before taking action. It is service-focused without making an unsupported promise."),
    _sjt("s07", "Seeing the big picture", "Your team is asked to cut a small recurring cost. The item is used by a partner service that supports people with limited access to digital channels.", [
        ("Check the wider service impact and alternatives with the partner before recommending a cut.", "This considers the public outcome as well as the local budget."),
        ("Recommend the cut because it meets your team's saving target.", "This optimises a local measure without understanding wider consequences."),
        ("Reject any change without checking whether a lower-cost alternative exists.", "This protects the current arrangement but does not test value or impact."),
        ("Ask the partner to absorb the cost without explaining the reason.", "This shifts a problem rather than assessing the overall service."),
    ], "A", "A is stronger because it links the saving to the wider service and checks who may be affected before recommending action."),
    _sjt("s08", "Changing and improving", "A repeated spreadsheet task takes several hours each month. A colleague proposes an automated formula, but the source data is often inconsistent.", [
        ("Map the current process, test the formula on sample cases and keep a check for exceptions before wider use.", "This tests the improvement against real data and manages failure cases."),
        ("Automate the full process immediately to save time.", "An untested formula could spread errors quickly."),
        ("Reject automation because the data is imperfect.", "This misses the opportunity to improve while managing known limits."),
        ("Ask the colleague to own all future errors from the formula.", "This does not create a reliable control or shared ownership."),
    ], "A", "A makes improvement practical: test first, retain a proportionate control and learn from exceptions."),
    _sjt("s09", "Developing self and others", "You have completed a piece of analysis but are unsure how to explain one statistical limitation to a non-specialist audience.", [
        ("Ask a knowledgeable colleague to challenge your explanation, then revise it in plain language.", "This builds your understanding and improves the communication."),
        ("Remove the limitation so the answer sounds more confident.", "This could overstate what the analysis can support."),
        ("Copy technical wording from another report without checking it fits.", "This may be inaccurate and does not help you learn."),
        ("Avoid showing the analysis until you feel completely expert.", "This delays useful feedback and makes development harder."),
    ], "A", "A uses feedback constructively, protects accuracy and develops your capability."),
    _sjt("s10", "Leadership", "A small project has lost momentum. Two team members are waiting for each other to make the first move.", [
        ("Clarify the outcome and ownership with both people, agree the next milestone and check progress.", "This creates shared direction without assigning blame."),
        ("Take every task back yourself so delivery is certain.", "This may produce a short-term result but removes ownership and is hard to sustain."),
        ("Send a broad reminder to the whole team without naming a next step.", "A general reminder may not resolve the specific dependency."),
        ("Escalate both people immediately without first checking the blocker.", "This may be disproportionate when a simple clarification could help."),
    ], "A", "A gives the team direction, clarifies accountability and makes progress visible."),
    _sjt("s11", "Making effective decisions", "A dataset has a missing value for one region. The requested comparison is national, and the missing region is small but not negligible.", [
        ("Show the coverage gap, test a reasonable sensitivity range and explain how it affects the national figure.", "This keeps the analysis useful while exposing uncertainty."),
        ("Treat the missing region as zero without explanation.", "This embeds a strong assumption that may bias the result."),
        ("Drop the region and describe the result as fully national.", "This overstates coverage."),
        ("Refuse to calculate anything until the data is perfect.", "This may be unnecessarily restrictive if a transparent estimate is possible."),
    ], "A", "A best combines analytical usefulness with honest treatment of a material data gap."),
    _sjt("s12", "Working together", "A policy colleague and a finance colleague disagree about whether a proposal is affordable. You are asked to help prepare a joint note.", [
        ("Ask each colleague to state the assumptions behind their view, then build a shared comparison of costs and outcomes.", "This makes the disagreement testable and supports joint work."),
        ("Use the finance view because cost is easier to quantify.", "This ignores policy outcomes and may create a false choice."),
        ("Write two separate conclusions and avoid reconciling them.", "This preserves disagreement but does not help the reader decide."),
        ("Ask the most senior colleague to settle it before checking assumptions.", "This may shortcut useful evidence and collaboration."),
    ], "A", "A enables both perspectives to be tested against shared assumptions and the intended outcomes."),
    _sjt("s13", "Integrity", "A friend asks you to share a non-public draft policy paper because they are interested in the subject.", [
        ("Decline to share it and explain that you can point them to public material instead.", "This protects information and offers a safe alternative."),
        ("Send it privately after removing the department name.", "Removing a name does not make an unpublished paper safe to share."),
        ("Summarise the most sensitive parts from memory.", "This still discloses information that is not public."),
        ("Ask another colleague to forward it so the request is not linked to you.", "This transfers rather than resolves the confidentiality issue."),
    ], "A", "A is clearly best because it protects confidential material and redirects to information that can be shared."),
    _sjt("s14", "Delivering at pace", "A new request arrives while you are finishing two agreed tasks due today. The requester says their work is urgent but gives no reason or deadline.", [
        ("Ask what decision or deadline is driving the request, explain your current commitments and agree priorities with your lead.", "This tests urgency and manages competing work transparently."),
        ("Drop both agreed tasks and start the new request immediately.", "This may jeopardise committed work without confirming the new priority."),
        ("Ignore the request until your tasks are finished.", "This avoids a useful conversation and may create an unseen risk."),
        ("Promise all three tasks today, then work late if needed.", "This makes a promise before checking scope and capacity."),
    ], "A", "A is best because it clarifies the need, communicates constraints and agrees a realistic priority."),
    _sjt("s15", "Communicating and influencing", "You need to explain a technical finding to a community group with different levels of familiarity with the topic.", [
        ("Start with the question the finding answers, use a simple example and invite questions about limits.", "This centres the audience and preserves nuance."),
        ("Read the full technical method aloud to demonstrate rigour.", "Detail without context may make the finding harder to use."),
        ("Remove all caveats so the message is easy to remember.", "A simple message should not become misleading."),
        ("Assume the group already knows the terminology and move quickly.", "This risks excluding people and missing misunderstanding."),
    ], "A", "A is audience-focused, clear and honest about what the finding can and cannot tell them."),
    _sjt("s16", "Managing a quality service", "A colleague discovers that a template gives applicants an outdated email address. A few people may already have used it.", [
        ("Correct the template, alert the relevant team and check whether recent applicants need a direct update.", "This fixes the source and considers people already affected."),
        ("Correct the template only; the old address may still work.", "This leaves a possible service failure uninvestigated."),
        ("Wait for a complaint before changing anything.", "This allows an avoidable problem to continue."),
        ("Send a general apology to every applicant without checking who was affected.", "This may cause confusion and does not target the issue accurately."),
    ], "A", "A deals with both the root cause and the possible impact on applicants, while checking before sending unnecessary messages."),
    _sjt("s17", "Seeing the big picture", "A local project reports strong take-up, but another region has not been able to run the same service because of staffing constraints.", [
        ("Separate what the local result shows from what can be generalised, and identify the conditions needed elsewhere.", "This prevents an early local result being overstated."),
        ("Recommend national expansion based only on local take-up.", "Take-up alone does not establish wider feasibility or impact."),
        ("Ignore the local result until every region has identical staffing.", "This discards useful learning that could inform future design."),
        ("Compare regions without accounting for their different capacity.", "The comparison would risk attributing differences to the wrong cause."),
    ], "A", "A places a local result in context and asks what would need to be true for a wider decision."),
    _sjt("s18", "Changing and improving", "A team receives repeated feedback that a report is difficult to read. The underlying analysis is sound, but time for redesign is limited.", [
        ("Ask a few intended readers to identify the hardest section, then make a small testable change.", "This uses user evidence and focuses limited time."),
        ("Add more pages of explanation to cover every possible question.", "More material may make the report harder to use."),
        ("Keep the design because the analysis is technically correct.", "Accuracy matters, but usefulness also depends on clear communication."),
        ("Change the colours and layout without testing the content flow.", "A cosmetic change may not address the actual problem."),
    ], "A", "A starts with the readers' problem and tests a proportionate improvement rather than guessing."),
    _sjt("s19", "Developing self and others", "A new starter asks you to review their first draft. It has a useful idea but misses an important source and has no clear conclusion.", [
        ("Explain the key gap, ask what conclusion they want the reader to reach and agree a focused revision.", "This gives actionable feedback and supports their thinking."),
        ("Rewrite the whole draft yourself and send it back without comment.", "This may improve the document but teaches little and removes ownership."),
        ("Say it is fine to protect their confidence.", "Kindness without honest feedback leaves a material problem in place."),
        ("List every grammar issue before discussing the missing evidence.", "This gives lower-priority feedback before the central issue."),
    ], "A", "A is constructive because it prioritises evidence and purpose while helping the colleague develop the next draft."),
    _sjt("s20", "Leadership", "A partner has not delivered a contribution needed for a shared report. The deadline is close, and the reason is unclear.", [
        ("Contact the partner to understand the blocker, agree a realistic handover and tell your lead about the deadline risk.", "This combines collaboration with responsible escalation."),
        ("Remove the partner's contribution and describe the report as jointly agreed.", "This misrepresents the work and may damage trust."),
        ("Wait until the deadline passes before asking what happened.", "This removes the opportunity to manage the risk."),
        ("Complete their section from assumptions and attribute it to them.", "This creates accuracy and integrity problems."),
    ], "A", "A takes ownership of the shared outcome, checks the facts and communicates the risk early."),
    _sjt("s21", "Making effective decisions", "Two options have similar costs. One has stronger evidence of benefit but could take longer to implement; the other can start quickly but has uncertain impact.", [
        ("Compare the evidence, timing and consequences against the decision-maker's priorities, then state the trade-off.", "This makes the decision criteria explicit rather than reducing it to one measure."),
        ("Choose the faster option because visible action is always better.", "Speed is relevant but does not settle whether the option works."),
        ("Choose the option with the strongest evidence without considering timing.", "Evidence matters, but implementation timing may also be material."),
        ("Avoid recommending either and present the options without analysis.", "This withholds useful judgement from the decision-maker."),
    ], "A", "A supports a balanced decision by applying relevant criteria and explaining the trade-off."),
    _sjt("s22", "Working together", "A meeting is dominated by two confident voices. A quieter analyst has been working closely with the data under discussion.", [
        ("Invite the analyst to share their evidence, then make space for others to respond.", "This broadens the evidence base without assuming the analyst's view."),
        ("End the discussion quickly and decide based on the loudest views.", "This risks overlooking relevant evidence."),
        ("Ask the analyst to email you privately after the meeting.", "This may help later but excludes their contribution from the shared discussion."),
        ("Tell the two confident speakers to stop contributing.", "This may silence useful input instead of making the discussion more balanced."),
    ], "A", "A creates space for relevant expertise and a more inclusive discussion while still allowing challenge."),
    _sjt("s23", "Integrity", "A performance measure looks better after a definition changed halfway through the year. A draft chart shows the old and new periods as one continuous series.", [
        ("Mark the definition change clearly and, if possible, show a comparable series or explain why it is unavailable.", "This protects the reader from a misleading comparison."),
        ("Keep one continuous line because the new measure is the official one now.", "A changed definition can make the trend look comparable when it is not."),
        ("Remove the chart and say nothing about the change.", "This avoids a misleading visual but hides useful context."),
        ("Adjust the earlier values until the line looks smooth.", "This alters evidence without a defensible method."),
    ], "A", "A is transparent about the break in series and gives the reader the best available basis for comparison."),
    _sjt("s24", "Delivering at pace", "A manager asks for a one-page summary of a long report by tomorrow morning. You have not read the whole report yet.", [
        ("Agree the audience and decision needed, scan the report structure and key evidence, then flag any parts not yet checked.", "This focuses effort on the user's need and keeps the limits visible."),
        ("Read every footnote before drafting any summary.", "This may be unnecessary for a one-page decision summary and risks the deadline."),
        ("Use the executive summary as your own checked conclusion without reading further.", "This may miss qualifications relevant to the requested decision."),
        ("Decline because a full read is impossible overnight.", "A scoped, transparent summary may still be achievable."),
    ], "A", "A scopes the work, checks the material evidence and is honest about remaining limits."),
]


INTERVIEW_QUESTIONS = {
    "motivation": [
        {"id": "m01", "q": "What draws you to this role, and which part of its day-to-day work do you most want to learn?", "followup": "What have you done so far to test that this kind of work suits you?", "skills": ["motivation", "research"]},
        {"id": "m02", "q": "Why this organisation rather than another place doing broadly similar work? Use evidence, not reputation alone.", "followup": "What detail did you find that changed or sharpened your view?", "skills": ["motivation", "research"]},
        {"id": "m03", "q": "Which issue in finance, politics or public policy would you like to work on, and why does it matter to you?", "followup": "What is one reasonable counterargument to your view?", "skills": ["motivation", "analysis"]},
        {"id": "m04", "q": "What would make your first year in a junior role a successful year?", "followup": "How would you know that you were making progress?", "skills": ["motivation", "learning"]},
        {"id": "m05", "q": "Tell me about a part of this role that you expect to find difficult, and how you would approach it.", "followup": "What support or feedback would help you improve?", "skills": ["self-awareness", "resilience"]},
        {"id": "m06", "q": "Which experience has most shaped the kind of work you want to do next?", "followup": "What would you do differently with what you know now?", "skills": ["motivation", "reflection"]},
    ],
    "competency": [
        {"id": "c01", "q": "Tell me about a time you used evidence or data to make a recommendation.", "followup": "How did you check that your conclusion was robust?", "skills": ["analysis", "communication"]},
        {"id": "c02", "q": "Describe a time you worked with someone whose priorities differed from yours.", "followup": "What did you do when you disagreed?", "skills": ["teamwork", "influencing"]},
        {"id": "c03", "q": "Tell me about a deadline you had to meet while protecting the quality of your work.", "followup": "What did you prioritise, and what did you communicate?", "skills": ["planning", "resilience"]},
        {"id": "c04", "q": "Give an example of a mistake or setback and what you changed afterwards.", "followup": "How can you tell that the change has worked?", "skills": ["learning", "integrity"]},
        {"id": "c05", "q": "Describe a time you explained a complex idea to someone unfamiliar with it.", "followup": "How did you adapt your explanation to the audience?", "skills": ["communication", "influencing"]},
        {"id": "c06", "q": "Tell me about a time you took responsibility without being asked.", "followup": "How did you make sure you had the right authority and support?", "skills": ["initiative", "judgement"]},
        {"id": "c07", "q": "Describe a time you had to organise several pieces of work at once.", "followup": "What did you do when your plan changed?", "skills": ["planning", "delivery"]},
        {"id": "c08", "q": "Tell me about a time you influenced a decision without having formal authority.", "followup": "What evidence or relationship mattered most?", "skills": ["influencing", "communication"]},
    ],
    "strengths": [
        {"id": "s01", "q": "Which kind of problem gives you energy, and what do you do when you encounter one?", "followup": "When has that strength been useful to someone else?", "skills": ["self-awareness", "analysis"]},
        {"id": "s02", "q": "Do you prefer to start with the detail or the overall purpose? How do you make sure you do not miss the other view?", "followup": "Can you give a recent example?", "skills": ["self-awareness", "judgement"]},
        {"id": "s03", "q": "What do people rely on you for in a team?", "followup": "How have you checked that this is genuinely helpful?", "skills": ["teamwork", "self-awareness"]},
        {"id": "s04", "q": "What do you do when you have to learn an unfamiliar topic quickly?", "followup": "How do you decide what is reliable enough to use?", "skills": ["learning", "research"]},
        {"id": "s05", "q": "When are you at your most effective, and what conditions help you do your best work?", "followup": "How do you adapt when those conditions are not available?", "skills": ["self-awareness", "resilience"]},
        {"id": "s06", "q": "Which task would you happily spend more time getting better at?", "followup": "What have you already done to build that skill?", "skills": ["learning", "motivation"]},
    ],
    "finance": [
        {"id": "f01", "q": "Explain the difference between revenue, profit and cash flow to a non-finance colleague.", "followup": "Can a profitable organisation run short of cash? Why?", "skills": ["finance", "communication"]},
        {"id": "f02", "q": "A project's costs are 8% above budget halfway through the year. What would you check before recommending action?", "followup": "How would you distinguish a one-off timing issue from a forecast overrun?", "skills": ["finance", "analysis"]},
        {"id": "f03", "q": "What does a higher interest rate usually change for a borrower, a saver and an organisation assessing investment?", "followup": "What assumptions could make those effects differ?", "skills": ["finance", "economics"]},
        {"id": "f04", "q": "How would you assess whether a forecast is useful when the underlying assumptions are uncertain?", "followup": "How might a sensitivity analysis help?", "skills": ["finance", "analysis"]},
        {"id": "f05", "q": "What is the difference between a nominal and a real return?", "followup": "Why does the choice of inflation measure matter?", "skills": ["finance", "economics"]},
        {"id": "f06", "q": "If two investments have different upfront costs and benefits over time, how would you compare them?", "followup": "What does discounting represent, and what can it not decide for you?", "skills": ["finance", "analysis"]},
        {"id": "f07", "q": "What checks would you make before trusting a spreadsheet model you had inherited?", "followup": "How would you document a change to it?", "skills": ["finance", "accuracy", "integrity"]},
        {"id": "f08", "q": "How would you explain the difference between a budget, a forecast and an actual result?", "followup": "What would you investigate in a large variance?", "skills": ["finance", "communication"]},
    ],
    "policy": [
        {"id": "p01", "q": "How would you turn a broad policy problem into a question that can be investigated?", "followup": "How would you decide which evidence to collect first?", "skills": ["policy analysis", "research"]},
        {"id": "p02", "q": "A policy has a plausible theory but mixed evaluation evidence. How would you brief a decision-maker?", "followup": "What would you say about uncertainty and the next useful test?", "skills": ["policy analysis", "communication"]},
        {"id": "p03", "q": "How would you identify who may gain or lose from a proposed public policy?", "followup": "How would you include groups who are not easy to reach?", "skills": ["stakeholders", "policy analysis"]},
        {"id": "p04", "q": "What makes a policy recommendation implementable as well as attractive in principle?", "followup": "Which delivery constraints would you test early?", "skills": ["policy analysis", "delivery"]},
        {"id": "p05", "q": "How would you respond if a minister or senior stakeholder asked for a stronger conclusion than the evidence supports?", "followup": "How can you be clear without being obstructive?", "skills": ["integrity", "influencing"]},
        {"id": "p06", "q": "What is the difference between an output, an outcome and an impact in a public programme?", "followup": "Why can the distinction matter when judging value for money?", "skills": ["policy analysis", "evaluation"]},
        {"id": "p07", "q": "How would you balance a national objective with different local conditions?", "followup": "What would you measure before scaling an approach?", "skills": ["policy analysis", "judgement"]},
        {"id": "p08", "q": "How would you write a one-page briefing when the evidence is incomplete and views are contested?", "followup": "What belongs in the recommendation, and what belongs in the caveat?", "skills": ["written communication", "analysis"]},
    ],
    "commercial": [
        {"id": "a01", "q": "Choose a recent development you have independently followed. How could it affect a business or public body, and what would you check before acting on it?", "followup": "Which part of your view is fact, and which part is your interpretation?", "skills": ["commercial awareness", "analysis"]},
        {"id": "a02", "q": "How would you keep your commercial awareness current without relying on headlines alone?", "followup": "How do you compare sources with different incentives?", "skills": ["commercial awareness", "research"]},
        {"id": "a03", "q": "Pick an industry you follow. What pressures shape its costs, customers and investment choices?", "followup": "Which assumption in your answer would you want to verify?", "skills": ["commercial awareness", "analysis"]},
        {"id": "a04", "q": "How can a change in regulation create both costs and opportunities for an organisation?", "followup": "Who would you speak to before judging the net effect?", "skills": ["commercial awareness", "judgement"]},
        {"id": "a05", "q": "Tell me about an economic or political issue you have followed recently, without assuming one outcome is certain.", "followup": "What evidence would make you revise your view?", "skills": ["commercial awareness", "critical thinking"]},
        {"id": "a06", "q": "What questions would you ask to understand how an organisation creates value and where it faces risk?", "followup": "How would your questions differ for a public body?", "skills": ["commercial awareness", "research"]},
    ],
}


ASSESSMENT_EXERCISES = [
    {
        "id": "group-case",
        "kind": "Group case",
        "title": "A service under pressure",
        "minutes": 12,
        "brief": "Your group has 12 minutes to advise a fictional local partnership. A public advice service has a fixed budget. Demand rose by 18% in one year; waiting time is now 9 days against a 5-day aim. A new digital form may reduce repeat contacts, but some users have limited internet access. Staff capacity cannot increase this quarter. Agree two actions, one measure for each, and one risk to monitor.",
        "prompt": "Write the opening of your contribution: how would you structure the discussion, include quieter voices and help the group reach a decision?",
        "rubric": ["Frame the objective", "Use the evidence given", "Balance access and capacity", "Invite and build on others", "Finish with a decision and measures"],
    },
    {
        "id": "policy-briefing",
        "kind": "Written policy briefing",
        "title": "A short evidence note",
        "minutes": 15,
        "brief": "A fictional pilot offered evening appointments at four sites. Attendance rose at two sites, was unchanged at one and fell at one. The comparison period overlaps with a seasonal change. Costs were higher than planned because of overtime. Senior colleagues need a recommendation on whether to extend the pilot. No further evidence is available in this exercise.",
        "prompt": "Draft a concise recommendation with the decision needed, evidence, uncertainty, options and next step. Do not invent evidence that is not in the brief.",
        "rubric": ["State the decision needed", "Separate evidence from inference", "Explain uncertainty", "Compare realistic options", "Give a proportionate next step"],
    },
    {
        "id": "in-tray",
        "kind": "In-tray exercise",
        "title": "Four items, one hour",
        "minutes": 10,
        "brief": "It is 09:00. A director needs a two-line update by 09:30 on a delayed data return. A colleague asks you to proofread a routine note due tomorrow. A supplier says an invoice may be duplicated and payment is due today. A partner has sent an unverified figure for a public statement at noon. You cannot finish everything at once.",
        "prompt": "Set out your order of action, who you would contact, what you would verify and what you would tell your manager.",
        "rubric": ["Prioritise risk and deadline", "Verify before repeating a claim", "Protect public money", "Communicate early", "Delegate or renegotiate sensibly"],
    },
]
