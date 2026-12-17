"""Policy organisations: think tanks, policy institutes, research foundations and policy-minded charities (UK + Brussels).

Collects EVERY job each organisation lists (the scorer filters later). One organisation per entry in ORGS below; each is
read on its own, so one that fails is reported and the rest carry on.

How each is read (see feeds.py): the employer's applicant-tracking feed when it has one (Workable, Greenhouse, Lever,
Ashby, Teamtailor, Recruitee, Personio, BambooHR, Pinpoint, Workday, iCIMS), otherwise its careers page: links that look
like single vacancies are opened once for their title, text and closing date. A careers page with no vacancy today
simply gives 0 jobs.

Some sites refuse plain requests (Cloudflare / Vercel checks): they are marked chrome_only and are read only with
--chrome, through a Chrome you opened yourself with open_chrome.command (port 9235). Tick any check in that window.

Run:   python policy_orgs.py                 every organisation (except chrome_only), full run
       python policy_orgs.py --limit 5       test: stop after 5 jobs saved
       python policy_orgs.py --org IPPR      one organisation (name contains)
       python policy_orgs.py --chrome        also the chrome_only ones (needs open_chrome.command first)
       python policy_orgs.py --list          show the list
Writes policy_orgs.sqlite (table jobs + org_runs + job_order) and policy_orgs_jobs.csv. Exit 0 ok, 1 some failed, 2 all blocked.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import runner  # noqa: E402

SOURCE = "policy_orgs"
DB_FILE = os.path.join(HERE, "policy_orgs.sqlite")
CSV_FILE = os.path.join(HERE, "policy_orgs_jobs.csv")


def O(name, platform, slug, **kw):
    return {"name": name, "platform": platform, "slug": slug, **kw}


P = "page"
ORGS = [
    # ---- organisations with an applicant-tracking feed (complete lists)
    O("Chatham House", "workable", "chathamhouse", location="London"),
    O("Nesta", "greenhouse", "nesta"),
    O("E3G", "bamboohr", "e3g"),
    O("Green Alliance", "teamtailor", "greenalliance"),
    O("Institute for Strategic Dialogue", "recruitee", "isdglobal"),
    O("Sutton Trust", "teamtailor", "suttontrust-1655458652"),
    O("Full Fact", "teamtailor", "fullfact"),
    O("Royal Society", P, "https://royalsociety.occupop-careers.com/", opts={"render": True, "match": r"occupop-careers\.com/.+"}, location="London"),
    O("ClientEarth", "pinpoint", "jobs.clientearth.org"),
    O("Social Mobility Foundation", "pinpoint", "socialmobility", location="London"),
    O("Open Society Foundations", "workday", "osfglobal/wd5/OSF"),
    O("Wellcome", "workday", "wellcome/wd3/Wellcome"),
    O("RAND Europe and RAND", "workday", "rand/wd5/External_Career_Site"),
    O("Frontier Economics", "workday", "frontiereconomics/wd3/Frontier_Economics_Careers"),
    O("Friends of Europe", "teamtailor", "friendsofeurope-1721722951", location="Brussels"),
    O("European Council on Foreign Relations", "personio", "ecfr"),
    O("International Crisis Group", "recruitee", "crisisgroup"),
    O("Future of Life Institute", "lever", "futureof-life"),
    O("Epoch AI", "lever", "epoch-ai"),
    O("Apollo Research", "lever", "apolloresearch"),
    O("Centre for Effective Altruism", "ashby", "centreforeffectivealtruism"),
    O("Founders Pledge", "teamtailor", "founderspledge"),
    O("Oxford Economics", "pinpoint", "oxfordeconomics"),
    O("Impact on Urban Health", "pinpoint", "gsttfoundation", location="London"),
    O("Alan Turing Institute", P, "https://alanturinginstituteweb.eploy.net/vacancies/vacancy-search-results.aspx",
      opts={"match": r"/vacancies/\d+/[a-z0-9\-]+\.html"}, location="London"),
    # ---- careers pages (UK think tanks and policy institutes)
    O("IPPR", P, "https://www.ippr.org/jobs"),
    O("Resolution Foundation", P, "https://www.resolutionfoundation.org/about-us/opportunities/", location="London"),
    O("Institute for Government", P, "https://www.instituteforgovernment.org.uk/about-us/careers/current-vacancies", location="London"),
    O("NIESR", P, "https://niesr.ac.uk/careers", location="London"),
    O("Demos", P, "https://demos.co.uk/work-with-us/", opts={"exclude": r"collaborate-on|partner-on|listen-and"}, location="London"),
    O("Centre for Policy Studies", P, "https://cps.org.uk/about/vacancies/", location="London"),
    O("Institute of Economic Affairs", P, "https://iea.org.uk/jobs/", location="London"),
    O("Onward", P, "https://ukonward.com/work-with-us/", opts={"exclude": r"partner-with-us|business-network|support-us"}, location="London"),
    O("Nuffield Trust", P, "https://www.nuffieldtrust.org.uk/about/jobs-and-opportunities", location="London"),
    O("Ada Lovelace Institute", P, "https://www.adalovelaceinstitute.org/about/jobs/"),
    O("Centre for the Governance of AI", P, "https://www.governance.ai/opportunities"),
    O("New Economics Foundation", P, "https://neweconomics.org/about/work-with-us", location="London"),
    O("Joseph Rowntree Foundation", P, "https://www.jrf.org.uk/careers"),
    O("Fabian Society", P, "https://fabians.org.uk/about-us/recruitment/", location="London"),
    O("Centre for Social Justice", P, "https://www.centreforsocialjustice.org.uk/about/jobs", location="London"),
    O("Policy Connect", P, "https://policyconnect.org.uk/about/careers/", location="London"),
    O("British Future", P, "https://www.britishfuture.org/about-us/jobs/", location="London"),
    O("Education Policy Institute", P, "https://epi.org.uk/jobs/", location="London"),
    O("British Foreign Policy Group", P, "https://bfpg.co.uk/careers", location="London"),
    O("Henry Jackson Society", P, "https://henryjacksonsociety.org/vacancies/", location="London"),
    O("Adam Smith Institute", P, "https://www.adamsmith.org/careers", location="London"),
    O("Legatum Institute", P, "https://www.prosperity.com/join-us/", location="London"),
    O("Pensions Policy Institute", P, "https://www.pensionspolicyinstitute.org.uk/about-us/vacancies/", location="London"),
    O("Nuffield Foundation", P, "https://www.nuffieldfoundation.org/about/careers", opts={"exclude": r"privacy-notice|applicant-guidance"}, location="London"),
    O("Global Witness", P, "https://globalwitness.org/en/careers/current-vacancies/"),
    O("Centre for the Study of Existential Risk", P, "https://www.cser.ac.uk/people/join-us/", location="Cambridge"),
    O("Institute for AI Policy and Strategy", P, "https://www.iaps.ai/careers"),
    O("Bennett School of Public Policy", P, "https://www.bennettschool.cam.ac.uk/about-us/careers/", location="Cambridge"),
    O("Centre for Progressive Policy", P, "https://www.progressive-policy.net/about-us/careers", location="London"),
    O("Centre for London", P, "https://centreforlondon.org/about/jobs/", location="London"),
    O("Climate Change Committee", P, "https://www.theccc.org.uk/about/careers/", location="London"),
    O("Ember", P, "https://ember-energy.org/about/careers/"),
    O("Tax Justice Network", P, "https://taxjustice.net/jobs/"),
    O("Positive Money", P, "https://positivemoney.org/work-with-us/", location="London"),
    O("Institute of Development Studies", P, "https://www.ids.ac.uk/work-with-us/", opts={"exclude": r"training-and-organisational"}, location="Brighton"),
    O("IIED", P, "https://www.iied.org/jobs-internships", location="London"),
    O("Hansard Society", P, "https://www.hansardsociety.org.uk/about/careers/jobs", location="London"),
    O("Electoral Reform Society", P, "https://electoral-reform.org.uk/who-we-are/jobs/", location="London"),
    O("Unlock Democracy", P, "https://unlockdemocracy.org.uk/jobs"),
    O("Centre for Mental Health", P, "https://www.centreformentalhealth.org.uk/about-us/jobs/", location="London"),
    O("Nuffield Council on Bioethics", P, "https://www.nuffieldbioethics.org/work-with-us/", location="London"),
    O("Wilton Park", P, "https://www.wiltonpark.org.uk/careers/", location="Steyning, West Sussex"),
    O("Economics Observatory", P, "https://www.economicsobservatory.com/join-us"),
    O("British Academy", P, "https://www.thebritishacademy.ac.uk/about/jobs/", opts={"render": True, "match": r"/about/jobs/[a-z0-9\-]+/?$"}, location="London"),
    O("Grantham Research Institute (LSE)", P, "https://www.lse.ac.uk/granthaminstitute/about/vacancies/", opts={"exclude": r"\{\{"}, location="London"),
    O("Royal United Services Institute (RUSI)", P, "https://app.heyplumm.com/rusi/careers/uk", location="London"),
    O("UK in a Changing Europe", P, "https://ukandeu.ac.uk/about/"),
    O("Foreign Policy Centre", P, "https://fpc.org.uk/about/"),
    O("Localis", P, "https://www.localis.org.uk/about/"),
    O("Institute for Employment Studies", P, "https://www.employment-studies.co.uk/about/vacancies"),
    O("Centre for Net Zero", P, "https://www.centrefornetzero.org/careers", chrome_only=True),
    O("Westminster Foundation for Democracy", P, "https://www.wfd.org/jobs", chrome_only=True),
    # ---- Brussels / Europe
    O("Bruegel", P, "https://www.bruegel.org/careers", location="Brussels"),
    O("CEPS", P, "https://www.ceps.eu/about-ceps/career-opportunities/", location="Brussels"),
    O("European Policy Centre", P, "https://www.epc.eu/vacancies/", location="Brussels"),
    O("Carnegie Europe", P, "https://carnegieendowment.org/europe/employment-opportunities-at-carnegie-europe", location="Brussels"),
    O("ODI Global", P, "https://odi.org/en/careers/", opts={"exclude": r"recruitment-process|careers-faqs|consultancies"}),
    O("EU Institute for Security Studies", P, "https://www.iss.europa.eu/opportunities", location="Paris / Brussels"),
    O("Egmont Institute", P, "https://egmontinstitute.be/jobs-internships-and-opportunities/", location="Brussels"),
    O("Centrum fur Europaische Politik (cep)", P, "https://www.cep.eu/cep-institute/jobs.html"),
    O("SIPRI", P, "https://www.sipri.org/about/vacancies", location="Stockholm"),
    O("Jacques Delors Centre (Hertie School)", P, "https://www.hertie-school.org/en/jobs", location="Berlin"),
    O("German Marshall Fund", P, "https://www.gmfus.org/about/careers"),
    # ---- sites that refuse plain requests (read with --chrome)
    O("Chatham House careers page", P, "https://www.chathamhouse.org/about-us/careers", chrome_only=True, location="London"),
    O("IISS", P, "https://www.iiss.org/about-us/careers/", chrome_only=True, location="London"),
    O("Institute for Fiscal Studies", P, "https://ifs.org.uk/vacancies", chrome_only=True, location="London"),
    O("The King's Fund", P, "https://www.kingsfund.org.uk/about-us/jobs", chrome_only=True, location="London"),
    O("Health Foundation", P, "https://www.health.org.uk/about-the-foundation/jobs", chrome_only=True, location="London"),
    O("Social Market Foundation", P, "https://www.smf.co.uk/about-us/vacancies/", chrome_only=True, location="London"),
    O("Tony Blair Institute for Global Change", P, "https://institute.global/careers", chrome_only=True),
    O("Policy Exchange", P, "https://policyexchange.org.uk/about-us/careers/", chrome_only=True, location="London"),
    O("Bright Blue", P, "https://www.brightblue.org.uk/vacancies/", chrome_only=True, location="London"),
    O("Transparency International UK", P, "https://www.transparency.org.uk/careers", chrome_only=True, location="London"),
    O("Clingendael", P, "https://www.clingendael.org/vacancies", chrome_only=True, location="The Hague"),
    O("Institute for European Environmental Policy", P, "https://ieep.eu/about-us/vacancies/", chrome_only=True),
]

if __name__ == "__main__":
    sys.exit(runner.run(SOURCE, "Policy organisations", ORGS, DB_FILE, CSV_FILE))
