"""Built-in question banks, written for this app (not copied from any test publisher).

Everything here is fictional or general knowledge. Names such as Calder Mutual, Wexmoor or Marlow are invented.
"""
import random
import re

# ------------------------------------------------------------------ verbal reasoning (True / False / Cannot say)
# Each passage has statements: (statement, T/F/C, why)
VERBAL = [
    {"id": "v01", "passage": "Calder Mutual ran a six-month pilot in which 120 claims handlers worked from home three days a week. The average number of claims processed per handler rose by 8% during the pilot, but customer complaints about call waiting times also rose slightly. Managers said that most of the complaints came in the first two months, when two phone systems were being merged. The company has not yet decided whether to extend the pilot to other teams.",
     "st": [("Claims handlers processed more claims on average during the pilot.", "T", "The passage says the average rose by 8%."),
            ("The rise in complaints was caused by the pilot.", "C", "Managers link the complaints to a phone-system merger, but the passage does not say what caused them, so we cannot tell."),
            ("All claims handlers worked from home five days a week.", "F", "They worked from home three days a week."),
            ("Calder Mutual will extend the pilot to other teams.", "C", "The company has not yet decided, so the passage neither confirms nor rules it out.")]},
    {"id": "v02", "passage": "When prices rise faster than wages, households can buy less with the same income, a situation economists call a fall in real wages. Central banks often raise interest rates to slow price rises, which makes borrowing more expensive. Higher rates can reduce spending, but they can also slow business investment. Most economists agree that the effects take many months to show fully.",
     "st": [("A fall in real wages means households can afford less than before.", "T", "That is how the passage defines it."),
            ("Raising interest rates always reduces inflation within a month.", "F", "The passage says effects take many months, and it never says 'always'."),
            ("Higher interest rates make borrowing cheaper.", "F", "The passage says borrowing becomes more expensive."),
            ("Central banks are the only institutions that can influence prices.", "C", "The passage says nothing about other institutions.")]},
    {"id": "v03", "passage": "A county council consulted residents on closing three of its twelve libraries to save £1.4 million a year. Of the 2,300 people who responded, 61% opposed the closures. The council said responses would be considered alongside usage figures and the cost of keeping each building open. One councillor argued that mobile libraries could replace the closed buildings at a lower cost.",
     "st": [("The proposal would close a quarter of the council's libraries.", "T", "Three out of twelve is one quarter."),
            ("More than half of the people who responded opposed the closures.", "T", "61% is more than half."),
            ("The council has promised to follow the majority view of respondents.", "F", "The council said responses would be considered alongside other factors, which is not a promise to follow them."),
            ("Mobile libraries would cost less than keeping the buildings open.", "C", "A councillor argued this, but the passage does not say it is true.")]},
    {"id": "v04", "passage": "Northgate Bank received 9,000 applications for its graduate scheme this year, up from 7,500 last year. It offered 150 places in both years. Applicants complete an online test, then a video interview, then attend an assessment centre. Northgate says that candidates who prepare for the online tests are no more likely to succeed at the assessment centre than those who do not.",
     "st": [("The number of applications rose by 20%.", "T", "The rise of 1,500 on 7,500 is 20%."),
            ("The bank offered more places this year than last year.", "F", "It offered 150 places in both years."),
            ("Candidates attend the assessment centre before the video interview.", "F", "The order is online test, video interview, then assessment centre."),
            ("Preparing for tests makes no difference to whether you get a job offer.", "C", "Northgate only comments on success at the assessment centre, not on offers overall.")]},
    {"id": "v05", "passage": "The Wexmoor government introduced a levy on single-use plastic bags in 2018. Within two years, bag use at large retailers fell by roughly 70%. Small retailers were exempt from the levy until 2021. Critics claim that shoppers switched to thicker reusable bags, which use more plastic per bag, although there is no official data on how many such bags were bought.",
     "st": [("Small retailers had to charge the levy from the start.", "F", "They were exempt until 2021."),
            ("Bag use at large retailers fell by about 70% within two years.", "T", "Stated directly."),
            ("Shoppers bought more thick reusable bags after the levy.", "C", "Critics claim it, but there is no official data."),
            ("The levy was introduced in 2021.", "F", "It was introduced in 2018; 2021 is when small retailers were included.")]},
    {"id": "v06", "passage": "Auditors are required to be independent of the companies they audit. A listed company must normally change its auditor at least every twenty years and must put the audit out to tender at least every ten. Some argue that long relationships make auditors too comfortable; others say that new auditors need time to understand complex businesses.",
     "st": [("A listed company must normally put its audit out to tender at least every ten years.", "T", "Stated directly."),
            ("Auditors who have worked with a company for a long time are definitely less reliable.", "C", "The passage gives both views and does not say which is right."),
            ("Every company must change its auditor every twenty years.", "F", "The rule applies to listed companies, and the passage says 'normally'."),
            ("Some people think new auditors need time to understand complex businesses.", "T", "That is the second argument in the passage.")]},
    {"id": "v07", "passage": "In the town of Ashby, the average house price is now 9.2 times average annual earnings, up from 7.8 times a decade ago. The local council has granted planning permission for 1,400 new homes, of which 30% must be affordable. Building has not yet started on any of them. Local campaigners say the town's roads cannot cope with the extra traffic.",
     "st": [("The council has required that some of the new homes be affordable.", "T", "30% must be affordable."),
            ("420 of the new homes must be affordable.", "T", "30% of 1,400 is 420."),
            ("House prices in Ashby have risen faster than earnings over the decade.", "T", "The ratio of prices to earnings went up, so prices rose faster."),
            ("Building work is expected to start next year.", "C", "The passage only says it has not yet started.")]},
    {"id": "v08", "passage": "A survey of 800 employees at a financial services firm found that 72% had completed the mandatory data protection training on time. Of those who had not, most said they could not find time during the working day. The firm has since allowed one hour a week of protected time for training. The survey did not ask whether employees found the training useful.",
     "st": [("More than 200 of the surveyed employees did not complete the training on time.", "T", "28% of 800 is 224."),
            ("Most employees who missed the training said it was not useful.", "F", "The survey did not ask about usefulness; they mostly said they lacked time."),
            ("The firm has introduced protected time for training.", "T", "One hour a week."),
            ("Protected time will raise completion rates.", "C", "It is a reasonable guess, but the passage gives no results.")]},
    {"id": "v09", "passage": "Select committees in the House of Commons scrutinise the work of government departments. Each committee has a chair and members drawn from different parties, in rough proportion to the parties' seats in the House. Committees can call ministers, civil servants and outside experts to give evidence. They publish reports with recommendations, and the government is expected to respond in writing, but it is not obliged to accept the recommendations.",
     "st": [("Select committee members all come from the governing party.", "F", "They come from different parties."),
            ("Committees can ask civil servants to give evidence.", "T", "Stated directly."),
            ("The government must carry out every committee recommendation.", "F", "It is not obliged to accept them."),
            ("The government always publishes its written response within two months.", "C", "The passage gives no timescale.")]},
    {"id": "v10", "passage": "Between 2015 and 2020 the proportion of 18 to 24-year-olds in Dunmore who held a savings account rose from 54% to 63%. Over the same period the average balance held in these accounts fell. Researchers suggested that more young people were opening accounts because of app-based banking, but said they had not tested this explanation.",
     "st": [("A higher proportion of young people in Dunmore held savings accounts in 2020 than in 2015.", "T", "63% against 54%."),
            ("The total amount saved by young people in Dunmore fell.", "C", "More people saved but with smaller average balances, so the total could have gone either way."),
            ("App-based banking caused the rise in account holding.", "C", "It is only a suggestion that has not been tested."),
            ("In 2015 fewer than half of young people in Dunmore held a savings account.", "F", "54% is more than half.")]},
    {"id": "v11", "passage": "A trial of four-day working weeks involved 61 organisations and about 2,900 employees. At the end, 56 organisations said they would continue the arrangement, and 18 said they had made it permanent. Employee surveys reported lower stress and fewer sick days. Because organisations chose to take part, the trial may not reflect how the policy would work across the whole economy.",
     "st": [("More than nine in ten of the organisations planned to continue.", "T", "56 out of 61 is about 92%."),
            ("The organisations in the trial were chosen at random.", "F", "They chose to take part."),
            ("Eighteen organisations made the four-day week permanent.", "T", "Stated directly."),
            ("A four-day week would reduce sick days across the whole economy.", "C", "The passage warns the trial may not reflect the whole economy.")]},
    {"id": "v12", "passage": "A rail operator reported that 87% of its trains arrived within five minutes of the timetable last year, compared with 82% the year before. It credited the improvement partly to new signalling on its busiest line. Passenger groups pointed out that cancellations, which are not counted as late arrivals, rose over the same period.",
     "st": [("Punctuality improved compared with the previous year.", "T", "87% against 82%."),
            ("New signalling was the only reason for the improvement.", "F", "The operator credited it 'partly'."),
            ("Cancelled trains are counted as late in the 87% figure.", "F", "The passage says cancellations are not counted as late arrivals."),
            ("There were more cancellations than in the year before.", "T", "Passenger groups said they rose.")]},
]

# ------------------------------------------------------------------ situational judgement (options listed BEST FIRST)
SJT = [
    {"id": "s01", "domain": "work", "text": "You discover a mistake in a spreadsheet you sent to a client yesterday. It changes one total by about 2%.",
     "opts": [("Tell your manager straight away, prepare a corrected version and explain clearly what changed.", "Prompt and open. It lets your manager decide how to handle the client and shows you take ownership."),
              ("Quietly send a corrected version without comment.", "It fixes the numbers, but hides the change. The client may already have used the old figure."),
              ("Wait to see whether the client notices.", "A gamble with the client's trust, and the problem may grow."),
              ("Tell the client the error came from the data supplier.", "Dishonest if untrue, and it shifts blame instead of solving the problem.")]},
    {"id": "s02", "domain": "work", "text": "Two colleagues disagree about how to approach a task. You need input from both by Friday.",
     "opts": [("Talk to each separately to understand their concerns, then bring them together around the shared goal.", "Understands both views first and focuses on the outcome you all need."),
              ("Ask your manager to decide which approach to use.", "Reasonable if talks fail, but too early: it skips a chance to solve it yourself."),
              ("Go with whichever approach you personally prefer.", "Ignores one colleague and may cause resentment."),
              ("Wait until they sort it out themselves.", "Puts the deadline at risk.")]},
    {"id": "s03", "domain": "work", "text": "Your manager gives you a new urgent task when you already have a full week of work. You cannot do both in time.",
     "opts": [("Tell your manager early, explain your current workload and ask which tasks should take priority.", "Early, honest and gives the manager the information to decide."),
              ("Work late all week and say nothing.", "Might work once, but hides a capacity problem and risks quality and burnout."),
              ("Do both quickly and hope quality does not suffer.", "Risks mistakes on both tasks."),
              ("Quietly drop the older task.", "Someone may still be relying on it and nobody has agreed to the change.")]},
    {"id": "s04", "domain": "work", "text": "A colleague regularly describes your work as their own in team meetings.",
     "opts": [("Raise it privately and factually, and ask them to credit contributions correctly.", "Direct and fair: they may not realise the effect."),
              ("Start sending short written updates of your work to the team and your manager.", "Constructive and makes your work visible, though it does not address the behaviour."),
              ("Complain about them to other colleagues.", "Spreads conflict and does not fix anything."),
              ("Stop sharing your work with them.", "Harms the team and the work itself.")]},
    {"id": "s05", "domain": "work", "text": "A client asks you for information about another client's results, saying it is for comparison.",
     "opts": [("Politely decline, explain that you keep client information confidential, offer public benchmarks, and tell your manager.", "Protects confidentiality, stays helpful and keeps your manager informed."),
              ("Decline without explanation.", "Protects confidentiality but is unhelpful and may seem rude."),
              ("Share a general figure with no names.", "It may still identify the other client and breaks the confidentiality principle."),
              ("Give it to them because they are an important client.", "A serious breach of trust and possibly of the rules.")]},
    {"id": "s06", "domain": "work", "text": "In a group project, one member has not delivered their part and the deadline is in three days.",
     "opts": [("Speak to them privately to find out what is wrong, offer help and agree a clear task and time.", "Finds the cause and gives them a fair chance to fix it."),
              ("Divide their work among the others without saying anything.", "Solves the immediate problem but leaves the cause and the unfairness."),
              ("Report them to the course tutor straight away.", "Sometimes needed, but should follow an attempt to resolve it directly."),
              ("Leave them out of the final submission.", "Unfair and may break the project rules.")]},
    {"id": "s07", "domain": "work", "text": "You must present to senior leaders tomorrow. A colleague's data arrives late and two of its figures do not add up.",
     "opts": [("Check with the colleague, then present what you are confident about and say clearly which figures are still being checked.", "Honest, uses the time well and avoids misleading leaders."),
              ("Ask for the presentation to be postponed.", "Possible, but should come after trying to check and limit the problem."),
              ("Present the figures as they are.", "Risks passing on errors to senior people."),
              ("Remove the figures that do not add up without saying so.", "Hides a gap and may leave the audience with a false picture.")]},
    {"id": "s08", "domain": "work", "text": "Your manager gives you critical feedback on a report you were proud of.",
     "opts": [("Listen, ask for specific examples, and agree what to change next time.", "Shows maturity and helps you improve."),
              ("Accept it, but privately doubt it and change nothing.", "Wastes the feedback."),
              ("Explain why you wrote the report that way and defend it.", "Understandable, but turns feedback into an argument."),
              ("Ask colleagues to confirm that your manager is wrong.", "Undermines your manager and avoids the issue.")]},
    {"id": "s09", "domain": "work", "text": "You notice a colleague has accidentally emailed a customer list to someone outside the company.",
     "opts": [("Tell the colleague promptly and make sure it is reported through the company's data-breach procedure.", "Data breaches usually have deadlines and rules. Quick reporting limits the harm."),
              ("Tell the colleague and leave it to them to deal with.", "Helpful, but nobody may report it formally."),
              ("Assume they have noticed and do nothing.", "They may not have, and time matters."),
              ("Mention it to other colleagues as a joke.", "Unprofessional and does not fix the problem.")]},
    {"id": "s10", "domain": "work", "text": "You are offered an interesting extra project when you are already at capacity, and you want to progress.",
     "opts": [("Say you are interested, explain your current workload and ask what could be moved to make room.", "Shows ambition and honesty about capacity."),
              ("Accept it and try to fit everything in.", "Enthusiastic but risks quality and burnout."),
              ("Accept it and quietly stop another task.", "Others may be relying on that task."),
              ("Refuse flatly.", "Misses a chance and may look unambitious.")]},
    {"id": "s11", "domain": "work", "text": "Your team uses a process that you think is inefficient.",
     "opts": [("Collect evidence of the problem, try an improvement on a small scale and propose it to the team.", "Evidence-based and respectful of the team."),
              ("Change how you do your own part without telling anyone.", "May create inconsistency and surprises."),
              ("Complain about the process to colleagues.", "Creates negativity without a solution."),
              ("Say nothing and carry on.", "Misses a chance to improve things.")]},
    {"id": "s12", "domain": "work", "text": "You are given a task but the brief is unclear and your manager is travelling for two days.",
     "opts": [("Write down your understanding of the task, send specific questions, and start on the parts that are clear.", "Moves things forward and gives your manager something quick to confirm."),
              ("Guess what is wanted and complete the whole task.", "Risks wasted work."),
              ("Wait until your manager returns.", "Wastes two days."),
              ("Ask a colleague to do the task for you.", "Avoids responsibility and does not solve the unclear brief.")]},
    {"id": "p01", "domain": "public", "text": "A minister's office asks for a briefing in two hours. You have three sources and one of them contradicts the others.",
     "opts": [("Present the evidence including the contradiction, and give your assessment of how reliable each source is.", "Objective and honest. Ministers need to know where the evidence is uncertain."),
              ("Choose the source that supports the minister's known view.", "Breaches objectivity and impartiality."),
              ("Leave out the conflicting source to keep the briefing simple.", "Misleads by omission."),
              ("Say there is not enough time and do not provide a briefing.", "Unhelpful. A short, honest briefing with caveats is possible.")]},
    {"id": "p02", "domain": "public", "text": "A member of the public emails your department asking for information about a decision. You are not sure whether it can be released.",
     "opts": [("Acknowledge the request, check with the information rights team and respond within the legal deadline.", "Follows the process, is transparent and meets legal duties."),
              ("Send everything they ask for.", "Could release information that should be protected."),
              ("Refuse, saying that it is confidential.", "Refusals need a legal reason, not an assumption."),
              ("Ignore the email.", "Missing the legal deadline could be a breach.")]},
    {"id": "p03", "domain": "public", "text": "You are asked to draft a speech containing a claim that you believe the evidence does not support.",
     "opts": [("Raise the concern with your manager, show the evidence and offer accurate alternative wording.", "Honest and constructive. It lets the decision-maker choose with the facts."),
              ("Write it as asked, with a note in the margin.", "Weaker: the claim may still be delivered."),
              ("Refuse to draft the speech at all.", "Too rigid when there is a way to fix the claim."),
              ("Tell a journalist that the speech is misleading.", "A serious breach of confidentiality, whatever the concern. Use internal routes first.")]},
    {"id": "p04", "domain": "public", "text": "You personally disagree with a new government policy but you are assigned to help implement it.",
     "opts": [("Implement it professionally, and raise any concerns about the evidence or delivery internally.", "Civil servants serve the elected government while giving honest advice."),
              ("Slow the work down so that it is less effective.", "Breaches the duty to serve the government of the day."),
              ("Tell colleagues your negative view to build resistance.", "Undermines impartiality and team trust."),
              ("Criticise the policy on social media.", "Breaches political impartiality.")]},
    {"id": "p05", "domain": "public", "text": "At a council reception desk, a resident angrily complains that their request has been ignored for weeks.",
     "opts": [("Listen calmly, acknowledge the problem, explain what you can and cannot do, and follow up through the proper route.", "Respectful and practical. It treats people fairly and fixes the issue."),
              ("Say this is not your department and refer them on without more help.", "Technically correct but dismissive."),
              ("Explain that the council is very busy and they must wait.", "Defensive and does not help."),
              ("Ask them to leave if they keep shouting, without trying to help.", "Safety may sometimes require it, but trying to help comes first.")]},
    {"id": "p06", "domain": "public", "text": "During a tender you manage, one supplier offers you tickets to a sports event.",
     "opts": [("Decline politely and record the offer under the gifts and hospitality policy.", "Protects fairness and transparency in the tender."),
              ("Accept but declare it after the contract is awarded.", "Acceptance during a tender looks like a conflict of interest even if you are fair."),
              ("Accept and say nothing.", "A breach of integrity rules."),
              ("Accept and give the supplier extra marks.", "Corrupt.")]},
    {"id": "p07", "domain": "public", "text": "You need another department's data for an urgent policy paper but they are slow to reply.",
     "opts": [("Explain the deadline and why it matters, ask exactly what they need from you and, if there is no progress, ask your manager to escalate.", "Collaborative first, then escalates through the right route."),
              ("Use older data and do not mention it.", "May mislead readers."),
              ("Go straight to their director.", "Skips normal working relationships."),
              ("Complain about them to colleagues.", "Does not help and spoils the working relationship.")]},
    {"id": "p08", "domain": "public", "text": "While drafting a proposal you notice it may disadvantage disabled service users.",
     "opts": [("Flag it to your manager and ask for an equality impact assessment before the proposal goes further.", "Public bodies must consider equality impacts, and early action is easiest."),
              ("Mention it casually to a colleague only.", "May go nowhere."),
              ("Assume that someone else has already considered it.", "Nobody may have."),
              ("Quietly delete the section that raises the problem.", "Hides an important risk.")]},
]

# ------------------------------------------------------------------ interview questions: (id, type, question, tip, skills)
TYPES = {
    "motivation": ("Motivation", "Why this job, this employer, this field."),
    "competency": ("Competency", "Real examples: use the STAR method."),
    "strengths": ("Strengths", "Self-awareness and fit."),
    "finance": ("Finance technical", "Core concepts that graduate finance interviews test."),
    "politics": ("Politics and policy", "How government and policy work."),
    "commercial": ("Commercial awareness", "How businesses and the economy work, using things you have really followed."),
}
INTERVIEW = [
    ("m01", "motivation", "Why do you want this role?", "Link three things: what the job involves, what you bring, and what you want to learn. Avoid prestige or pay as the main reason.", ""),
    ("m02", "motivation", "Why do you want to work for this organisation rather than a competitor?", "Name two specific things from their own materials (a programme, a value, a product, a remit) and say why they matter to you.", ""),
    ("m03", "motivation", "Why are you interested in a career in finance?", "Be specific about what draws you (problems, markets, clients) and show evidence of acting on it: reading, projects, societies.", ""),
    ("m04", "motivation", "Why are you interested in public policy or the civil service?", "Explain the problem you want to help solve, what you like about public service and what you have done to learn about it.", ""),
    ("m05", "motivation", "Where do you see yourself in five years?", "Show ambition tied to this employer's career paths, and a wish to learn. Do not be too precise about titles.", ""),
    ("m06", "motivation", "Why should we hire you rather than other graduates?", "Pick two strengths that match the advert, each backed by a one-line example.", ""),
    ("m07", "motivation", "What do you know about our recent work?", "Only mention things you have actually read. Give one fact, why it matters and one question it raised for you.", "commercial awareness"),
    ("m08", "motivation", "What would you do if you did not get this job?", "Show resilience and a plan: you would ask for feedback, keep building skills and apply again.", "resilience"),
    ("c01", "competency", "Tell me about a time you worked effectively in a team to achieve a goal.", "State your own role clearly. Say 'I' for what you did and 'we' for the team result.", "teamwork"),
    ("c02", "competency", "Describe a time you led others or took the lead without being asked.", "Show how you got agreement and what the result was, not just that you were in charge.", "leadership"),
    ("c03", "competency", "Tell me about a disagreement with someone and how you resolved it.", "Be fair to the other person, show listening, and finish with what you learned.", "influencing, stakeholder management"),
    ("c04", "competency", "Tell me about a time you worked under pressure to meet a tight deadline.", "Show how you prioritised and what you did to protect quality.", "time management, resilience"),
    ("c05", "competency", "Describe a complex problem you solved. How did you approach it?", "Show how you broke it down, what options you considered and how you checked the answer.", "problem solving, analytical"),
    ("c06", "competency", "Tell me about a time you failed or made a mistake. What did you learn?", "Pick a real, modest mistake. Spend most of the time on what you changed afterwards.", "resilience, integrity"),
    ("c07", "competency", "Describe a time you persuaded someone to change their mind.", "Explain what you understood about their concerns and how you tailored your argument.", "influencing, communication"),
    ("c08", "competency", "Give an example of when you went beyond what was asked.", "Show that you spotted the need yourself and followed it through to a result.", "initiative"),
    ("c09", "competency", "Tell me about a time when attention to detail mattered.", "Describe how you checked your work and what could have gone wrong without it.", "attention to detail"),
    ("c10", "competency", "Tell me about a time you had to adapt to a significant change.", "Show a positive response and what you did differently.", "adaptability"),
    ("c11", "competency", "Describe a time you used data or evidence to make or change a decision.", "Name the data, what you did with it and the decision that followed.", "analytical"),
    ("c12", "competency", "Tell me about a time you explained something complex to someone with no background in it.", "Show how you chose the level, used examples and checked they understood.", "communication"),
    ("c13", "competency", "How have you balanced several competing priorities?", "Describe your method for deciding what came first, with one concrete case.", "time management"),
    ("c14", "competency", "Describe a time you did the right thing when it was difficult.", "Explain the pressure, the principle and the outcome honestly.", "integrity"),
    ("c15", "competency", "Tell me about a time you built a relationship with a difficult stakeholder.", "Show how you found out what they cared about and what changed as a result.", "stakeholder management"),
    ("c16", "competency", "Tell me about feedback you received and what you did with it.", "Pick feedback that was a little uncomfortable and show clear action and improvement.", "resilience, communication"),
    ("s01", "strengths", "What are your three greatest strengths?", "Choose strengths relevant to the job and back each with a one-line example.", ""),
    ("s02", "strengths", "What is your biggest weakness?", "Choose a real, manageable weakness and explain what you are doing about it. Avoid disguised strengths.", ""),
    ("s03", "strengths", "What would your friends or colleagues say you do best?", "Use their words if possible, and add a short example.", ""),
    ("s04", "strengths", "What motivates you at work?", "Link to the job: problem solving, impact, learning, working with people.", ""),
    ("s05", "strengths", "What kind of environment do you work best in?", "Be honest but flexible. Show that you can work in several settings.", "adaptability"),
    ("s06", "strengths", "How do you handle stress?", "Give a practical routine (planning, exercise, asking for help) and an example of using it.", "resilience"),
    ("f01", "finance", "Walk me through the three financial statements and how they link.", "Income statement: revenue down to net income. Balance sheet: assets = liabilities + equity. Cash flow: operating, investing, financing. Net income feeds retained earnings and starts the cash flow statement; the cash flow statement's closing cash is the balance sheet's cash.", "analytical"),
    ("f02", "finance", "What is the difference between revenue, profit and cash flow?", "Revenue is sales; profit is revenue minus costs (on an accruals basis); cash flow is actual money in and out, which can differ because of timing, investment and borrowing.", "analytical"),
    ("f03", "finance", "How does a rise in interest rates affect bond prices, and why?", "Prices fall. Existing bonds pay fixed coupons that look less attractive when new bonds pay more, so their price drops. Longer-dated bonds move more.", "analytical"),
    ("f04", "finance", "What is the time value of money, and what is NPV?", "Money now is worth more than the same sum later because it can earn a return. NPV is the present value of future cash flows minus the initial cost; accept projects with positive NPV at the required return.", "analytical"),
    ("f05", "finance", "What does a price-to-earnings ratio tell you, and what are its limits?", "Share price divided by earnings per share: how much investors pay per £1 of earnings. Limits: accounting differences, cyclical or negative earnings, different growth and debt levels.", "analytical"),
    ("f06", "finance", "What is the difference between equity and debt financing?", "Debt must be repaid with interest and ranks first in a failure; equity gives ownership and no fixed repayment, but dilutes owners and costs more in expected return.", ""),
    ("f07", "finance", "What is working capital, and why does it matter?", "Current assets minus current liabilities: money tied up in stock, debtors and creditors. A profitable growing firm can still run out of cash if working capital grows faster than funding.", ""),
    ("f08", "finance", "What is diversification, and what risk can it not remove?", "Spreading investments so that one failure matters less. It reduces company-specific risk but not market-wide (systematic) risk.", ""),
    ("f09", "finance", "What is EBITDA, and why do people criticise it?", "Earnings before interest, tax, depreciation and amortisation. It is a rough measure of operating performance, but ignores the cost of capital spending, tax and debt.", ""),
    ("f10", "finance", "What does the Bank of England's Monetary Policy Committee do?", "It sets Bank Rate to meet the inflation target the government sets (2% CPI). Explain how changing rates affects borrowing, spending and prices.", ""),
    ("f11", "finance", "What is the yield curve, and what might an inverted one suggest?", "Yield against maturity. Normally it slopes upwards. Inverted (short rates above long rates) has often come before slowdowns, because markets expect rates to fall. It is a signal, not a guarantee.", ""),
    ("f12", "finance", "What is quantitative easing?", "A central bank creates reserves to buy assets such as government bonds, pushing down longer-term yields to support spending. Risks: inflation, distorted asset prices, difficulty unwinding.", ""),
    ("f13", "finance", "What are the roles of the FCA and the PRA?", "The FCA regulates conduct (treating customers fairly, market integrity). The PRA, part of the Bank of England, supervises the safety and soundness of banks, insurers and large investment firms.", ""),
    ("f14", "finance", "How would you value a company?", "Three main approaches: discounted cash flow, comparable multiples and (sometimes) asset value. Say what the key assumptions are and how you would test them.", "analytical"),
    ("f15", "finance", "Pitch me an investment idea that you actually follow.", "Only use something you have really researched: the thesis, the evidence, a rough view of valuation, the main risks and what would change your mind.", "commercial awareness"),
    ("f16", "finance", "A company's profit is rising but its cash balance is falling. Why might that be?", "Possible reasons: customers paying late, stock building up, big capital spending, debt repayments, dividends. Ask for the cash flow statement.", "analytical"),
    ("f17", "finance", "A company buys equipment for £10m in cash. What happens to the three statements?", "At purchase: cash falls by £10m and equipment rises by £10m on the balance sheet, with no income statement effect. Cash flow shows investing outflow. Later, depreciation reduces profit and the equipment value.", "analytical"),
    ("p01", "politics", "Explain how a bill becomes law in the UK.", "First reading, second reading, committee stage, report stage, third reading, then the same in the other House, resolving differences ('ping-pong'), then Royal Assent.", ""),
    ("p02", "politics", "What is the difference between a green paper and a white paper?", "A green paper is a consultation on ideas and options; a white paper sets out the government's firmer proposals, often before a bill.", ""),
    ("p03", "politics", "How does the policy cycle work?", "Agenda setting, formulation, decision, implementation, evaluation. The Treasury's Green Book uses ROAMEF: rationale, objectives, appraisal, monitoring, evaluation, feedback.", "analytical"),
    ("p04", "politics", "What is the difference between primary and secondary legislation?", "Primary legislation is Acts of Parliament. Secondary legislation, such as statutory instruments, is made by ministers under powers an Act gives them.", ""),
    ("p05", "politics", "What is devolution, and which areas are typically devolved?", "Transfer of powers to Scotland, Wales and Northern Ireland. Areas such as health and education are generally devolved, while defence and foreign affairs are reserved to Westminster. Details differ between nations.", ""),
    ("p06", "politics", "How would you evaluate whether a policy has worked?", "Be clear about the objective, find a fair comparison (what would have happened anyway), choose indicators, weigh costs against benefits, and look at who gains and loses and any unintended effects.", "analytical"),
    ("p07", "politics", "What do select committees do?", "They scrutinise government departments by questioning ministers, officials and experts, and publish reports with recommendations that the government should respond to but need not accept.", ""),
    ("p08", "politics", "Choose a policy issue you care about. Set out the problem, two options and your recommendation.", "Structure: the problem and evidence, two realistic options, how each performs against cost, fairness and delivery, your pick and the main risk.", "problem solving, communication"),
    ("p09", "politics", "What does political impartiality mean for a civil servant in practice?", "Serving the elected government of the day, whichever party, while giving honest, evidence-based advice. The Civil Service Code values are integrity, honesty, objectivity and impartiality.", "integrity"),
    ("p10", "politics", "How would you brief a busy minister on a complex issue in one page?", "Bottom line first, then the recommendation, key evidence, options, risks and next steps. Plain language, with numbers that are checked.", "communication"),
    ("p11", "politics", "What is the role of HM Treasury?", "The UK government's economics and finance ministry: it sets public spending limits, tax policy and economic policy, and challenges departments' spending plans.", ""),
    ("p12", "politics", "What is a spending review?", "A government exercise, led by the Treasury, setting departments' budgets for several years ahead.", ""),
    ("p13", "politics", "What is judicial review?", "A court process that checks whether a public body acted lawfully, fairly and rationally. It looks at the decision process, not whether the policy is a good one.", ""),
    ("p14", "politics", "Who are the stakeholders in a local housing policy, and how would you engage them?", "Residents, tenants, developers, landlords, councillors, local businesses, charities. Map their interests and influence, use different methods for different groups and report back what changed.", "stakeholder management"),
    ("k01", "commercial", "Tell me about a business or economic story that you have followed, and why it matters.", "Choose something you really followed. State facts you can check, say who gains and loses, and give your own view. Do not invent details.", "commercial awareness"),
    ("k02", "commercial", "Pick a company you admire. How does it make money, and what are its main risks?", "Revenue sources, customers, costs, competitors, one or two key risks.", "commercial awareness"),
    ("k03", "commercial", "How might higher interest rates affect a company like this employer?", "Think about borrowing costs, customer demand, investment decisions and how it earns income. Show cause and effect.", "commercial awareness"),
    ("k04", "commercial", "What do you think are the biggest challenges facing our sector?", "Name two challenges you could defend with evidence and say what you would do about one.", "commercial awareness"),
    ("k05", "commercial", "How would a stronger pound affect UK exporters?", "UK goods become more expensive abroad, so volumes or margins may fall, while imported inputs become cheaper. Effects depend on pricing power and costs.", "commercial awareness"),
    ("k06", "commercial", "How do you keep up with business and economic news?", "Name real sources and habits, then give one example of something you learned and what you did with it.", "commercial awareness"),
    ("k07", "commercial", "If you were advising the Chancellor to raise £5bn, what would you consider?", "Compare options on revenue, fairness, behaviour change, ease of collection and political acceptability. Choose, with a reason and a risk.", "commercial awareness, analytical"),
    ("k08", "commercial", "How could AI change the work of this organisation?", "Give one realistic opportunity, one risk (accuracy, bias, data protection) and say how people stay in control.", "commercial awareness"),
]

RUBRIC = [
    ("structure", "Structure", "1: rambling, no order. 3: some order. 5: clear opening, logical steps (for competency questions: Situation, Task, Action, Result)."),
    ("specifics", "Specifics", "1: vague claims. 3: some detail. 5: concrete: what YOU did, names, numbers, the outcome."),
    ("relevance", "Relevance", "1: does not answer the question. 3: partly. 5: answers it directly and links to the role."),
    ("length", "Length", "1: far too short or too long. 3: close. 5: about 150 to 250 words typed (1.5 to 2 minutes spoken)."),
]

SKILLS = ["teamwork", "leadership", "communication", "problem solving", "analytical", "resilience", "initiative",
          "attention to detail", "time management", "adaptability", "influencing", "integrity", "stakeholder management",
          "commercial awareness"]
SKILL_RX = {
    "teamwork": r"team|collaborat", "leadership": r"\blead|\bled\b", "communication": r"explain|communicat|present|writing|brief",
    "problem solving": r"problem|complex|solve", "analytical": r"data|evidence|analy", "resilience": r"fail|mistake|setback|pressure|resilien|criticis|stress",
    "initiative": r"initiative|beyond|proactiv", "attention to detail": r"detail|accura", "time management": r"priorit|deadline|juggl|balance",
    "adaptability": r"adapt|change", "influencing": r"persuad|influenc|disagree|convince", "integrity": r"right thing|ethic|integrity|impartial",
    "stakeholder management": r"stakeholder|relationship|client|difficult", "commercial awareness": r"commercial|business|market|sector|econom",
}


def infer_skills(text):
    return [s for s, rx in SKILL_RX.items() if re.search(rx, text or "", re.I)]


ASKS = ["What does success look like in this role after the first six months?",
        "What would a typical week look like for someone in my position?",
        "How is feedback given to people early in their career here?",
        "What training or rotations would I get in my first year?",
        "What are the biggest challenges the team is facing at the moment?",
        "Who would I work with most closely, and how do the teams collaborate?",
        "What do the people who do best here have in common?",
        "How has the team changed over the last couple of years?",
        "What are the next steps in the process, and when should I expect to hear?",
        "Is there anything about my application you would like me to expand on?"]

# ------------------------------------------------------------------ assessment centre material
# In-tray items listed in priority order (most important and urgent first).
INTRAY = [
    {"id": "i01", "from": "Minister's private office", "subject": "Figures needed for Question Time", "body": "The minister needs three up-to-date figures on the regional grants scheme by 3pm today for a parliamentary question.", "action": "Do now", "why": "Ministerial deadline today and high visibility."},
    {"id": "i02", "from": "Data team", "subject": "Error found in published table", "body": "A colleague found a wrong total in last month's published statistics table. The error is small but already public.", "action": "Do now", "why": "Public errors need a quick correction and a note to users, and your manager should know."},
    {"id": "i03", "from": "Press office", "subject": "Journalist asking for comment", "body": "A journalist has asked for a comment on the scheme's delays by tomorrow midday.", "action": "Delegate", "why": "Media enquiries go through the press office, but you should send them the facts today."},
    {"id": "i04", "from": "Director", "subject": "Your view on the draft strategy", "body": "The director wants your comments on the draft strategy by Thursday.", "action": "Schedule", "why": "Important, but with time: block out time to give it a proper read."},
    {"id": "i05", "from": "Intern", "subject": "Stuck on a task", "body": "The intern says they cannot continue with their analysis because they do not have access to a file.", "action": "Reply briefly", "why": "A short reply unblocks someone else and costs you two minutes."},
    {"id": "i06", "from": "Line manager", "subject": "Quarterly report due next Friday", "body": "A reminder that the quarterly report is due a week on Friday and needs a first draft by Tuesday.", "action": "Schedule", "why": "Important and due soon, so plan the work now."},
    {"id": "i07", "from": "IT helpdesk", "subject": "Password expires in 7 days", "body": "Your network password will expire in seven days.", "action": "Do now", "why": "Takes two minutes and avoids being locked out later."},
    {"id": "i08", "from": "Supplier", "subject": "Query on a £300 invoice", "body": "A supplier is asking why an invoice for £300 has not been paid.", "action": "Delegate", "why": "A finance matter: pass it to the finance team with the details."},
    {"id": "i09", "from": "Stakeholder group", "subject": "Invitation to a roundtable next month", "body": "A stakeholder group has invited you to a roundtable discussion next month.", "action": "Schedule", "why": "Useful for relationships, and the date is a month away. Reply to say you will check and confirm."},
    {"id": "i10", "from": "HR", "subject": "Mandatory training due by end of month", "body": "A reminder that mandatory training must be finished by the end of the month.", "action": "Schedule", "why": "Must be done, but not urgent: put it in your diary."},
    {"id": "i11", "from": "Colleague", "subject": "Lunch tomorrow?", "body": "A colleague asks if you would like lunch tomorrow.", "action": "Reply briefly", "why": "Quick and friendly, and does not need time today."},
    {"id": "i12", "from": "Internal newsletter", "subject": "This month's newsletter", "body": "The monthly staff newsletter has been published.", "action": "File or ignore", "why": "No action needed. Read when time allows."},
]
INTRAY_ACTIONS = ["Do now", "Schedule", "Delegate", "Reply briefly", "File or ignore"]

BRIEFINGS = [
    {"id": "b1", "title": "Marlow District Council: how to spend an underspend",
     "task": "Write a one-page briefing for the Cabinet Member for Finance, recommending how to use a one-off underspend of £400,000. You have 25 minutes.",
     "facts": ["Option A: resurface three roads for £400,000. The council's survey says 34% of residents rank roads as their top concern.",
               "Option B: extend youth centre opening hours for two years at £200,000 a year. About 1,100 young people use the centres; anti-social behaviour reports are 12% higher than the county average.",
               "Option C: energy upgrades to the leisure centre costing £350,000 and saving an estimated £35,000 a year.",
               "The underspend is one-off money. Any option that costs money after two years would need new funding.",
               "Elections to the council are in 14 months."]},
    {"id": "b2", "title": "Cycle lane pilot: extend or stop?",
     "task": "Write a one-page briefing for a transport minister on whether to extend a city's cycle lane pilot to three more routes. You have 25 minutes.",
     "facts": ["Cycling trips on the pilot route rose by 22% over six months.",
               "Average car journey times on the route increased by 3 minutes at peak times (from 18 to 21 minutes).",
               "A survey found 40% of traders on the route said the lanes had hurt their takings; the council has not measured takings.",
               "Pilot cost: £1.2 million. Extending to three more routes is estimated at £3 million.",
               "58% of residents surveyed support extending the pilot; 31% oppose it; 11% are unsure."]},
    {"id": "b3", "title": "Free school meals for all primary pupils (fictional region)",
     "task": "Write a one-page briefing for the Wexmoor education minister on whether to extend free school meals to all primary pupils. You have 25 minutes.",
     "facts": ["Extending to all primary pupils would cost £90 million a year. There are 120,000 primary pupils.",
               "About 30% of pupils currently qualify for free meals.",
               "A small pilot reported attendance up 1.5 percentage points and no change in test scores after one year.",
               "Some families who qualify do not claim, because of stigma. Universal provision removes the need to claim.",
               "The education budget is fixed for three years, so £90 million would need to come from another area or from new funding."]},
]
GROUPS = [
    {"id": "g1", "title": "Community fund allocation",
     "case": "Your group has £500,000 to share between five projects and must agree the allocation in 20 minutes. Projects: Youth sports hub (asks for £180,000; about 400 young people), Community café (£120,000; about 90 users; creates 6 jobs), Bus link to the hospital (£250,000; about 1,200 users a month), Library refurbishment (£150,000; about 800 users), Flood defences for 30 homes (£300,000; protects homes valued at £6m).",
     "plan": ["0 to 3 min: read and note your own view. 3 to 5: agree roles and criteria.", "5 to 15 min: compare projects against the criteria; make sure everyone speaks.", "15 to 20 min: agree a final allocation and who will present it."]},
    {"id": "g2", "title": "Saving £2 million in a department",
     "case": "Your department must save £2 million a year. Options: stop a printed newsletter (saves £150,000), merge two regional offices (saves £900,000, 25 jobs affected), pause a training programme (saves £600,000), reduce a consultancy contract (saves £700,000, delays a digital project by a year), raise a service fee by 10% (raises £500,000, affects small charities).",
     "plan": ["Agree criteria first (impact on people, risk, ease, fairness).", "Test combinations that add up to £2m.", "Check the biggest risks for your preferred package and say how to reduce them."]},
]
GROUP_CHECKS = ["Did I help the group agree how to organise the task?", "Did I build on at least two other people's ideas by name?",
                "Did I bring a quieter person into the discussion?", "Did I use numbers from the case, not just opinions?",
                "Did I watch the time and say so out loud?", "Did I disagree politely, with a reason?", "Did I summarise and move to a decision?"]

# ------------------------------------------------------------------ job advert rules
# (regex, skill, interview type, question, test kind it suggests)
JOB_RULES = [
    (r"stakeholder|relationship|\bclients?\b|\bcustomers?\b", "stakeholder management", "competency", "Tell me about a time you built a good working relationship with someone who was hard to persuade or please.", "sjt"),
    (r"\bteams?\b|collaborat", "teamwork", "competency", "Tell me about a time your team had to work together to meet a goal. What was your part?", "sjt"),
    (r"analy[sz]|\bdata\b|insight|statistic|quantitative|numerate", "analytical", "competency", "Describe a time you used data or evidence to reach a conclusion. How did you check it?", "numerical"),
    (r"\bexcel\b|financial model|modelling|forecast|budget", "financial modelling", "finance", "How would you build a simple model to forecast revenue or costs for this team? What assumptions would you check?", "numerical"),
    (r"research", "research", "competency", "Tell me about a piece of research you carried out. How did you decide what mattered?", "verbal"),
    (r"\bbrief(ing|s)?\b|\breports?\b|\bwrit(e|ing)\b|\bdraft|communicat", "written communication", "competency", "Describe a time you had to explain something complicated in writing to a reader with little time.", "verbal"),
    (r"polic(y|ies)|legislation|regulation", "policy", "politics", "Pick a policy issue relevant to this role. What is the problem, what are the options, and what would you recommend?", "verbal"),
    (r"parliament|minister|select committee|government|civil service|public sector|local authority|council|\bnhs\b|public service", "public sector values", "politics", "What does political impartiality mean in practice for someone doing this job?", "sjt"),
    (r"\brisks?\b|compliance|regulator|\bfca\b|\baudit", "risk and regulation", "finance", "What are the main risks in the work described here, and how would you spot them early?", "sjt"),
    (r"\binvest|trading|\bmarkets?\b|\bassets?\b|portfolio|equit(y|ies)|\bbonds?\b|fixed income|banking|financ", "markets knowledge", "finance", "What affects the price of a bond or a share? Walk me through one example.", "numerical"),
    (r"\baccount(ing|ant|ants|s)?\b|ledger|reconcil|\btax", "accounting", "finance", "Walk me through the three financial statements and how they link.", "numerical"),
    (r"deadline|fast-paced|pressure|prioriti|multiple projects|tight", "time management", "competency", "Tell me about a time you had to juggle several priorities against deadlines. What did you drop or delay, and why?", "sjt"),
    (r"initiative|proactive|self-starter|ownership", "initiative", "competency", "Give an example of when you spotted something that needed doing and took the initiative.", None),
    (r"\blead|leadership|\bmanag", "leadership", "competency", "Describe a time you led others or took responsibility for an outcome without being asked.", "sjt"),
    (r"present(ation|ing)?\b|\bpitch", "presenting", "competency", "Tell me about a presentation you gave. How did you tailor it to the audience?", "verbal"),
    (r"attention to detail|accura|proofread|\bquality\b", "attention to detail", "competency", "Tell me about a time when attention to detail mattered. How did you check your work?", "numerical"),
    (r"commercial|\bbusiness\b|competitor|strateg", "commercial awareness", "commercial", "What are the biggest commercial challenges facing {company} or its sector, and what would you do about one?", "verbal"),
    (r"graduate scheme|graduate programme|assessment cent|rotation|\bgraduate\b", "graduate scheme", "motivation", "Why this programme, and what do you want to learn from it?", "logical"),
    (r"problem[- ]solving|\bsolve|complex", "problem solving", "competency", "Describe a complex problem you solved. How did you break it down?", "logical"),
    (r"\badapt|flexib|\bagile\b", "adaptability", "competency", "Tell me about a time you had to adapt quickly to something unexpected.", None),
    (r"econom", "economics", "politics", "Explain one economic concept relevant to this role to someone who has never studied economics.", "numerical"),
    (r"consult|engage|campaign|advocacy|influenc", "influencing", "competency", "Tell me about a time you persuaded someone to change their mind. What did you do?", "verbal"),
]
TEST_REASON = {"numerical": "numerical reasoning", "verbal": "verbal reasoning", "sjt": "situational judgement", "logical": "logical reasoning"}


def split_lines(text):
    out = []
    for part in re.split(r"[\r\n\u2022\u25aa\u2023]+|(?<=[.!?;])\s+", text or ""):
        s = re.sub(r"^[\s\-*\u2022\u00b7]+", "", part).strip()
        if len(s) >= 15:
            out.append(s[:300])
    return out


def analyse_advert(title, company, text):
    """Keyword rules: which advert line prompted which question and test. No AI."""
    title, company = (title or "").strip(), (company or "").strip()
    lines = split_lines(text)
    used_text = bool(lines)
    pool = lines + ([f"Job title: {title}"] if title else [])
    qs, hits = [], {}
    who = company or "this organisation"
    qs.append({"question": f"Why do you want the {title or 'role'} at {who}?", "qtype": "motivation", "skill": "motivation",
               "line": f"(From the job title) {title}" if title else "(general question)", "keyword": ""})
    for rx, skill, qtype, question, test in JOB_RULES:
        for ln in pool:
            m = re.search(rx, ln, re.I)
            if m:
                qs.append({"question": question.replace("{company}", who), "qtype": qtype, "skill": skill, "line": ln, "keyword": m.group(0)})
                if test:
                    hits.setdefault(test, []).append((skill, ln))
                break
    qs = qs[:13]
    mix = []
    for test in ("numerical", "verbal", "sjt", "logical"):
        h = hits.get(test)
        if h:
            skills = sorted({s for s, _ in h})
            mix.append({"kind": test, "n": min(12, 6 + 2 * len(h)), "line": h[0][1],
                        "reason": f"The advert points to {TEST_REASON[test]} ({', '.join(skills[:3])})."})
    if not mix:
        mix = [{"kind": "numerical", "n": 6, "line": "", "reason": "No clear signals in the advert, so this is a general graduate mix."},
               {"kind": "verbal", "n": 6, "line": "", "reason": "General graduate mix."}, {"kind": "sjt", "n": 4, "line": "", "reason": "General graduate mix."}]
    return {"questions": qs, "mix": mix, "used_text": used_text,
            "note": "" if used_text else "No advert text was available, so only the job title was used. Paste the advert text for better results."}


# ------------------------------------------------------------------ building questions from the banks
def _verbal_index():
    return {v["id"]: v for v in VERBAL}


def verbal_ids():
    return [f"ver:{v['id']}:{i}" for v in VERBAL for i in range(len(v["st"]))]


def sjt_ids():
    return [f"sjt:{s['id']}" for s in SJT]


def verbal_question(qid):
    _, vid, i = qid.split(":")
    v = _verbal_index()[vid]
    text, ans, why = v["st"][int(i)]
    return {"id": qid, "type": "verbal", "gen": "verbal", "skill": "Verbal reasoning", "level": 2, "secs": 40, "stem": v["passage"], "data": None,
            "question": "Statement: " + text, "options": ["True", "False", "Cannot say"], "answer": "TFC".index(ans),
            "explanation": [why, "True: the passage says so. False: the passage says the opposite. Cannot say: the passage does not settle it. Use only the passage, not what you know."],
            "meta": {"bank": vid}}


def sjt_question(qid):
    parts = qid.split(":")
    s = {x["id"]: x for x in SJT}[parts[1]]
    seed = parts[2] if len(parts) > 2 else "0"
    rng = random.Random(qid + "|" + seed)
    order = list(range(4))
    rng.shuffle(order)
    opts = [s["opts"][r][0] for r in order]
    scores = [1.0 if r == 0 else 0.5 if r == 1 else 0.0 for r in order]
    expl = ["This is a judgement, not a calculation. Below is our ranking from most to least effective, with reasons. Reasonable people may differ a little; the aim is to learn what employers value."]
    if s["domain"] == "public":
        expl.append("Public-sector tests usually reward the Civil Service Code values: integrity, honesty, objectivity and impartiality, plus following process and being open.")
    expl += [f"{n + 1}. {s['opts'][n][0]}  Why: {s['opts'][n][1]}" for n in range(4)]
    return {"id": qid if len(parts) > 2 else qid + ":0", "type": "sjt", "gen": "sjt", "skill": "Situational judgement" + (" (public sector)" if s["domain"] == "public" else ""),
            "level": 2, "secs": 60, "stem": s["text"], "data": None, "question": "Which response is the MOST effective?", "options": opts,
            "answer": order.index(0), "scores": scores, "explanation": expl, "meta": {"bank": s["id"]}}
