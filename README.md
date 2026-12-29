# C16 Job Finder
Toronto and remote-Canada technical support discovery. [Open the dashboard](https://hhaitam95.github.io/canada-c16-job-finder/).

## Sources
* Actions runs collect.py every six hours, on collector changes, and through workflow_dispatch. Reports include board failures and fresh matches. Listing counts overlap and do not measure unique vacancies. The feed is published with the built-in actions token. The live client loads it from main, with the Pages copy as a fallback.
* employers.json contains public company paths and names from https://builtintoronto.com/companies (Toronto directory pages 1–22). Only the first public job page per company is scanned. boards.json adds public Lever, Greenhouse and Ashby boards with GTA or Canadian activity. Neither list implies C16 participation.
* Official Ontario Job Bank Atom feeds, Eluta searches, Bilingual Source and Beyond Bilingual are separate channels. Job Bank syndication is a rolling sample. Older results stay up to 10 days, with an initial dated bank-cache.json fallback. Other failed sources retain data up to three days. Details show dates. Check the original posting before applying.
* Public LinkedIn search results are separate from the Actions scraper. A daily research task searches indexed postings and agency sites. linkedin.json rows have id (li- plus job number), company, title, city, url, salary, lang, permit, fit, seen (YYYY-MM-DD), notes. Only include public job links. Results age out after 14 days. Merged LinkedIn links appear inside the job details. Duplicate detection uses source IDs, URLs and normalized employer/title, so variants can remain and similar posts can merge.
* agencies.json includes the prior 33 firms and additional research leads. Use stable IDs and the existing schema, with public sources only. A matching Ontario recruiter licence from the December 21, 2026 export is a dated snapshot. It does not establish current licensing, C16 participation or no-fee recruitment. Hold unverified firms. The three BC records are separate. Do not upload personal registry data. C16 leads may refer to other industries or recruitment signals only.
* Strong matches and French leads are heuristics, not eligibility or fluency determinations. Screening includes questions or work authorization requirements. No application or outreach is sent automatically.

## Local testing
Install requests and beautifulsoup4 as pinned in the workflow. Run python3 collect.py and python3 -m http.server, then open the local site. Applications, saved roles, contacts and notes use localStorage within one browser origin. Export backups privately. Never commit them or alert emails.
The daily research pass also checks Job Bank postings directly and supplements the Atom feed via jobbank.json. These links expire at the advertised deadline or 14 days after the last check, whichever comes first.

## Daily queue and privacy

Today shows up to ten active, unsubmitted matches. A restriction, a flagged requirement, a stale check or a failed source keeps a job out. Open a row for the score components, evidence, link and date. Verify and Review first remain separate. The score estimates relevance, not the likelihood of an offer. The maximum weights are support 20, technical skills 20, regulated systems 15, seniority 15, French 15, incident ownership 10 and location 5. The queue also prioritizes specific domain matches, deadlines and positive hiring evidence.

The collector extracts public signals from posting text. evidence.json supplements them with dated, role-specific public research keyed by listing ID. Screening means a question or mention, not a refusal. International is not confirmation of C16. Never infer a company policy from a vacancy. Private assessments are recorded separately. Public permit research expires from classification after 14 days. Recheck the source before applying.

Use Connect Drive links to import the private dashboard JSON on your own browser. Reimport after package updates. Disconnect removes that local mapping. Never commit the mapping, backup, personal details, application responses or correspondence. Applications → View results uses only this browser's records, not an automatic Google Sheets sync. Record replies, interview progress and rejection reasons in the job dialog. Employers shows local history across roles.

Run python3 -m unittest test_collector before collector changes.

## Job Bank first

The default sort puts unsubmitted Job Bank postings explicitly open to applicants without a Canadian work permit first, ordered by deadline, followed by French leads and other jobs. Use the `Job Bank · open abroad` filter tag; Verify means the live posting still needs checking. International does not mean C16 confirmed. The collector also searches entry-level user/network support, customer service, administrative and operations bridge roles; it does not mark unknown eligibility as International. The daily research task checks alternative application methods. Optional public jobbank.json fields are `applyRoute`, `applyEmail`, `applyUrl`, `applyPhone`, `applySource`, `applyNote`, and `applyChecked`. Keep these sourced, distinguish current ad vs earlier ad vs general inquiry, and never publish private contacts or send applications automatically.

### Strict Job Bank intake

Only direct Job Bank postings with a verified vacancy-specific international eligibility section, a current deadline and a plausible technical support or bridge role enter the active dashboard. The collector records `bankEligibility: International` and `bankEligibilityChecked: YYYY-MM-DD` only from the actual eligibility section. The indexed official-posting research pass may add the same fields after confirming the exact reference, eligibility wording and deadline from an official Job Bank result. Never qualify syndicated partner or ambiguous ads from a job title or mirror alone. Refresh verification within 14 days. Unknown eligibility, restricted posts, remote AI contract aggregations and unrelated management roles stay out of active listings. Formerly saved or applied records remain in browser history. The Gmail and Drive actions use only the public posting reference to search the signed-in user’s own account (no private URLs, draft IDs or personal documents in the repository). When a new vacancy has no draft yet, use its public contact instructions.
