# Tranche diff — `38774ae94b32…`

Prior manifest sha: `bae7455d6b5d…`

## Summary

- **0** confirmed renames (Class A — safe to alias)
- **25** net-new content (Class B — ingest normally)
- **96** quarantined (Class C — manual review required)
- **0** restorations with byte-identical content (safe)
- **0** restorations with MODIFIED content (manual review required — possible tampering)
- **0** restorations with unknown bytes (no asset_url to verify)
- **40** removed upstream (no rename match)
- **0** field-only changes on existing cards
- **0** existing cards with a row added or withdrawn
- **4** dates unresolved (2-digit year, manual review)
- **3** dates still open from an earlier tranche (2-digit year, manual review)
- **121** release dates resolved by the release window

## Renames confirmed (Class A — safe to alias)

_None._

## Net-new content (Class B — ingest normally)

| card_id | title | filename |
| --- | --- | --- |
| `060b245344506d49` | FAA-UAP-D001, SkyWatch Incident Report, Atlantic Ocean, 2015 | FAA-UAP-D001-SkyWatch_Incident_Report_Atlantic_Ocean-2015.pdf |
| `106aef8619d09fe5` | FAA-UAP-D004, SkyWatch Incident Report, Atlantic Ocean, 2016 | FAA-UAP-D004-SkyWatch_Incident_Report_Atlantic_Ocean-2016.pdf |
| `25edd8c1a04e5089` | DOW-UAP-D274, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2019 | DOW-UAP-D274-US_Navy_Aviation_Hazard_Report_Atlantic_Ocean-2019.pdf |
| `32d89510251cd07b` | DOW-UAP-D270, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2014 | DOW-UAP-D270-US_Navy_Aviation_Hazard_Report_Atlantic_Ocean-2014.pdf |
| `39f083913ba64281` | FAA-UAP-D002, SkyWatch Incident Report, Atlantic Ocean, 2016 | FAA-UAP-D002-SkyWatch_Incident_Report_Atlantic_Ocean-2016.pdf |
| `433ebf23b076025b` | DOW-UAP-D275, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2014 | DOW-UAP-D275-US_Navy_Aviation_Hazard_Report_Atlantic_Ocean-2014.pdf |
| `518d4e90e55d57ed` | FAA-UAP-D005, SkyWatch Incident Report, Atlantic Ocean, 2020 | FAA-UAP-D005-SkyWatch_Incident_Report_Atlantic_Ocean-2020.pdf |
| `5fd95e8be1a4dc9e` | DOW-UAP-D238, Flash CIRVIS Evaluation, 1952 | DOW-UAP-D238- Flying_Object_Report_Washington_DC-1952.pdf |
| `6801203404932d10` | DOW-UAP-D241, Flying Object Report, Maryland, 1952 | DOW-UAP-D241-Flying_Object_Report_Maryland-1952.pdf |
| `6b849de67514db5c` | DOW-UAP-D235, Flying Object Report, Virginia and West Virginia, 1952 | DOW-UAP-D235-Flying_Object_Report_Virginia_and_West_Virginia-1952.pdf |
| `6cc5027c781c0bd3` | DOW-UAP-D249, Project Blue Book Case File, Maryland, 1952 | DOW-UAP-D249-Project_Blue_Book_Case_File_Maryland-1952.pdf |
| `80a9cebcdb90ed02` | DOW-UAP-D248, Project Blue Book Case File, Maryland, 1952 | DOW-UAP-D248-Project_Blue_Book_Case_File_Maryland-1952.pdf |
| `8771b0cad094e949` | DOW-UAP-D273, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2014 | DOW-UAP-D273-US_Navy_Aviation_Hazard_Report_Atlantic_Ocean-2014.pdf |
| `89e06625882a2038` | DOW-UAP-D272, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2014 | DOW-UAP-D272- US_Navy_Aviation_Hazard_Report_Atlantic_Ocean-2014.pdf |
| `8f85962ca364f8f9` | FAA-UAP-D003, SkyWatch Incident Report, Atlantic Ocean, 2016 | FAA-UAP-D003-SkyWatch_Incident_Report_Atlantic_Ocean-2016.pdf |
| `a08f8ff7dabf1c94` | DOW-UAP-D243, Flying Object Report, Maryland, 1952 | DOW-UAP-D243-Flying_Object_Report_Maryland-1952.pdf |
| `aa13bb669fd4f409` | DOW-UAP-D269, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2013 | DOW-UAP-D269-US_Navy_Aviation_Hazard_Report_Atlantic_Ocean-2013.pdf |
| `aa91f604cfbf2961` | FAA-UAP-D008, SkyWatch Incident Report, Vermont, 2023 | FAA-UAP-D008-SkyWatch_Incident_Report_Vermont-2023.pdf |
| `b387970a6993323c` | FAA-UAP-D011, SkyWatch Incident Report, Florida, 2024 | FAA-UAP-D011-SkyWatch_Incident_Report_Florida-2024.pdf |
| `b8349ba44ef30aff` | DOW-UAP-D240, Flying Object Report, Maryland, 1952 | DOW-UAP-D240-Flying_Object_Report_Maryland-1952.pdf |
| `ccaf880f1cf8f2ac` | DOW-UAP-D268, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2013 | DOW-UAP-D268-US_Navy_Aviation_Hazard_Report_Atlantic_Ocean-2013.pdf |
| `da64aec515cd1af5` | DOW-UAP-D245, Flying Object Report, Maryland, 1952 | DOW-UAP-D245-Flying_Object_Report_Maryland-1952.pdf |
| `e8a12fa8fe76164d` | FAA-UAP-D009, SkyWatch Incident Report, Arizona, 2023 | FAA-UAP-D009-SkyWatch_Incident_Report_Arizona-2023.pdf |
| `f1dbd4b57a662790` | DOW-UAP-D276, Smoke Object AARO Memorandum for Record, 2026 | DOW-UAP-D276-MFR_Reviewed_UAP_Smoke.pdf |
| `ff27abe1f6b61ccd` | DOW-UAP-D271, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2013 | DOW-UAP-D271-US-Navy_Aviation_Hazard_Report_Atlantic_Ocean-2013.pdf |

## Quarantined (Class C — MANUAL REVIEW REQUIRED)

### `01462c0ae7ae11fa` — DOW-UAP-D231, Flying Object Report, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D231-Flying_Object_Report_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `09794af6a3bc6a5e` — DOW-UAP-D260, Project Blue Book Case File, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D260-Project_Blue_Book_Case_File_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `099642ffe944f07a` — FAA-UAP-D006, SkyWatch Incident Report, Washington, 2022
- new byte_sha256: `unknown…`
- new asset_filename: `FAA-UAP-D006-SkyWatch_Incident_Report_Pacific_Ocean-2022.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `1112b7dd6ccb2120` — DOW-UAP-D196, Air Intelligence Information Report, Washington, 1957 — _same incident_location (Washington)_

### `0a239f61280c04b7` — DOW-UAP-D277- Flying_Saucers_March_1948_to_July_1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D277-Flying_Sacuers_March_1948_to_July_1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `118cdf31795e8688` — DOW-UAP-D227, Air Intelligence Information Report, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D227-Air_Intelligence_Information_Report_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _filename Levenshtein distance 3_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _filename Levenshtein distance 4_

### `150bb8c9ec2ec4ef` — DOW-UAP-D198, Air Intelligence Information Report, Japan, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D198-Air_Intelligence_Information_Report_Japan-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `46b0bdbffa5057ca` — DOW-UAP-D198, Air Intelligence Information Report, Japan, 1957 — _same agency + same incident_date (10/2/1957); same incident_location (Japan); matching numeric id 198; filename Levenshtein distance 0_
  - ★★ `9c56a31448466b18` — DOW-UAP-D205, Air Intelligence Information Report, Japan, 1956 — _same incident_location (Japan); filename Levenshtein distance 5_
  - ★ `3733c21347b9cf9c` — DOW-UAP-D202, Air Intelligence Information Report, Peru, 1957 — _filename Levenshtein distance 8_
  - ★ `f4ab0c81beca7768` — DOW-UAP-D197, Air Intelligence Information Report, Michigan, 1957 — _filename Levenshtein distance 7_
  - ★ `78cc379f877a9b6f` — DOW-UAP-D200, Air Intelligence Information Report, Peru, 1957 — _filename Levenshtein distance 8_
  - ★ `a174b43c290ec6b8` — DOW-UAP-D199, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 4_
  - ★ `277c4861b2c8f432` — DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 6_
  - ★ `aabeb328d198e646` — DOW-UAP-D191, Air Intelligence Information Report, Texas, 1957 — _filename Levenshtein distance 5_
  - ★ `40fedc1b5ac50804` — DOW-UAP-D192, Air Intelligence Information Report, Nebraska, 1957 — _filename Levenshtein distance 8_

### `19f8d58d2610e47d` — DOW-UAP-D236, Flying Object Report, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D236-Flying_Object_Report_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_

### `1a6803789389d94c` — DOW-UAP-D195, Air Intelligence Information Report, New Mexico, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D195-Air_Intelligence_Information_Report_New_Mexico-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `1692a5ac126b1882` — DOW-UAP-D195, Air Intelligence Information Report, New Mexico, 1957 — _same agency + same incident_date (11/4/1957); same incident_location (New Mexico); matching numeric id 195; filename Levenshtein distance 0_
  - ★★★ `410d4f43f987ebe0` — DOW-UAP-D194, Air Intelligence Information Report, New Mexico, 1957 — _same agency + same incident_date (11/4/1957); same incident_location (New Mexico); filename Levenshtein distance 1_
  - ★★ `12fdfdceb484077d` — DOW-UAP-D193, Air Intelligence Information Report, New Mexico, 1957 — _same incident_location (New Mexico); filename Levenshtein distance 1_

### `1b12388706b102b2` — DOW-UAP-D225, Air Intelligence Information Report, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D225-Air_Intelligence_Information_Report_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `1112b7dd6ccb2120` — DOW-UAP-D196, Air Intelligence Information Report, Washington, 1957 — _filename Levenshtein distance 7_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `1cbb3faf45fde18c` — DOW-UAP-D251, Project Blue Book Case File, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D251-Project_Blue_Book_Case_File_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_

### `1ea4aa21421ae21a` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D182-AAWSAP_Statement_of_Work_August-2008.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same agency + same incident_date (8/22/2008); same incident_location (Washington, D.C.); matching numeric id 182; filename Levenshtein distance 0_
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `1fba74109e14a796` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Related Issues, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `CIA-UAP-D025-Proposal_to_Consider_Psychological_Warfare_Implications_of_UFO_Related_Issues-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same agency + same incident_date (10/2/1952); same incident_location (Washington, D.C.); matching numeric id 25; filename Levenshtein distance 0_
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `218d3c1b9029790f` — DOW-UAP-D217, Air Intelligence Information Report, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D217-Air_Intelligence_Information_Report_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `1112b7dd6ccb2120` — DOW-UAP-D196, Air Intelligence Information Report, Washington, 1957 — _filename Levenshtein distance 7_

### `2336391652e464e7` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D187-DIA_Talking_Paper_for_Senator_Reid_Engagement_January-2009.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same agency + same incident_date (1/2/2009); same incident_location (Washington, D.C.); matching numeric id 187; filename Levenshtein distance 0_
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `2614d548abf00afe` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D186-DIA_Information_Memorandum_on_AATIP_AAWSAP_December-2010.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.); matching numeric id 186; filename Levenshtein distance 0_
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `261728141373c200` — DOW-UAP-D263, Project Blue Book Case File, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D263-Project_Blue_Book_Case_File_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_

### `283d3e74494d62e9` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 1952
- new byte_sha256: `unknown…`
- new asset_filename: `CIA-UAP-D027-Office_of_Scientific_Intelligence_Briefing_on_Flying_Saucers-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same agency + same incident_date (8/14/1952); same incident_location (Washington, D.C.); matching numeric id 27; filename Levenshtein distance 0_
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `2bec7c552fdf002a` — DOW-UAP-D205, Air Intelligence Information Report, Japan, 1956
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D205_Air_Intelligence_Information_Report_Japan-1956.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `9c56a31448466b18` — DOW-UAP-D205, Air Intelligence Information Report, Japan, 1956 — _same agency + same incident_date (12/17/1956); same incident_location (Japan); matching numeric id 205; filename Levenshtein distance 0_
  - ★★ `46b0bdbffa5057ca` — DOW-UAP-D198, Air Intelligence Information Report, Japan, 1957 — _same incident_location (Japan); filename Levenshtein distance 5_
  - ★ `3733c21347b9cf9c` — DOW-UAP-D202, Air Intelligence Information Report, Peru, 1957 — _filename Levenshtein distance 8_
  - ★ `78cc379f877a9b6f` — DOW-UAP-D200, Air Intelligence Information Report, Peru, 1957 — _filename Levenshtein distance 8_
  - ★ `a174b43c290ec6b8` — DOW-UAP-D199, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 8_
  - ★ `277c4861b2c8f432` — DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 6_

### `2bf3cd0066c4d9f1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D189-Air_Intelligence_Information_Report_Virginia-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same agency + same incident_date (10/13/1957); same incident_location (Virginia); matching numeric id 189; filename Levenshtein distance 0_
  - ★★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 3_
  - ★★ `f4ab0c81beca7768` — DOW-UAP-D197, Air Intelligence Information Report, Michigan, 1957 — _same agency + same incident_date (10/13/1957); filename Levenshtein distance 8_
  - ★ `a174b43c290ec6b8` — DOW-UAP-D199, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 7_

### `31142d2382afe7fa` — NARA-UAP-D001, Informal Correspondence Concerning UFO Recovery, George W. Bush Presidential Library, 2006
- new byte_sha256: `unknown…`
- new asset_filename: `NARA-UAP-D001-George_W_Bush_Presidential_Library_Informal_Correspondence_Concerning_UFO_Recovery_2006.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `35dd9f7cf7d7cb3f` — DOW-UAP-D262, Project Blue Book Case File, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D262-Project_Blue_Book_Case_File_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_

### `3744fffef738d748` — DOW-UAP-D221, Air Intelligence Information Report, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D221-Air_Intelligence_Information_Report_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 3_
  - ★★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 4_
  - ★ `277c4861b2c8f432` — DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 8_

### `37c98c6519fe820e` — DOW-UAP-D191, Air Intelligence Information Report, Texas, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D191-Air_Intelligence_Information_Report_Texas-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `aabeb328d198e646` — DOW-UAP-D191, Air Intelligence Information Report, Texas, 1957 — _same agency + same incident_date (11/2/1957); same incident_location (Texas); matching numeric id 191; filename Levenshtein distance 0_
  - ★ `46b0bdbffa5057ca` — DOW-UAP-D198, Air Intelligence Information Report, Japan, 1957 — _filename Levenshtein distance 5_
  - ★ `3733c21347b9cf9c` — DOW-UAP-D202, Air Intelligence Information Report, Peru, 1957 — _filename Levenshtein distance 7_
  - ★ `f4ab0c81beca7768` — DOW-UAP-D197, Air Intelligence Information Report, Michigan, 1957 — _filename Levenshtein distance 8_
  - ★ `78cc379f877a9b6f` — DOW-UAP-D200, Air Intelligence Information Report, Peru, 1957 — _filename Levenshtein distance 7_
  - ★ `a174b43c290ec6b8` — DOW-UAP-D199, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 5_
  - ★ `277c4861b2c8f432` — DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 6_
  - ★ `40fedc1b5ac50804` — DOW-UAP-D192, Air Intelligence Information Report, Nebraska, 1957 — _filename Levenshtein distance 6_

### `3b15eee7e4ab2adf` — DOW-UAP-D203, Air Intelligence Information Report, California, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D203-Air_Intelligence_Information_Report_California-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `a0af4c515f2652c5` — DOW-UAP-D203, Air Intelligence Information Report, California, 1957 — _same agency + same incident_date (9/5/1957); same incident_location (Canada); matching numeric id 203; filename Levenshtein distance 0_
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _filename Levenshtein distance 7_

### `3beb47c1e8fe2766` — DOW-UAP-D218, Air Intelligence Information Report, Maryland, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D218-Air_Intelligence_Information_Report_Maryland-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `46b0bdbffa5057ca` — DOW-UAP-D198, Air Intelligence Information Report, Japan, 1957 — _filename Levenshtein distance 8_
  - ★ `277c4861b2c8f432` — DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 8_

### `3c1bea102bcf6d3d` — DOW-UAP-D230, Flying Object Report, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D230-Flying_Object_Report_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `3ce8be2bc5df32c5` — DOW-UAP-D239, Flying Object Report, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D239-Flying_Object_Report_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `46980e5cb2dd5ca8` — DOW-UAP-D228, Air Intelligence Information Report, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D228-Air_Intelligence_Information_Report_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 3_
  - ★★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 4_

### `489b0d2796e42492` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D188-Review_of_AAWSAP_Contract_Deliverables_October-2009.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same agency + same incident_date (10/30/2009); same incident_location (Washington, D.C.); matching numeric id 188; filename Levenshtein distance 0_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `4957cfac5bb36849` — NARA-UAP-D002, George W. Bush Presidential Library, Informal Correspondence Concerning a Flying Disk Observation, 2004
- new byte_sha256: `unknown…`
- new asset_filename: `NARA-UAP-D002-George_W_Bush_Presidential_Library_Informal_Correspondence_Concerning_a_Flying_Disk_Observation_2004.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `49db6ad32f03b3d2` — DOW-UAP-D208, Unresolved UAP Report, California, 1965
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D208-Unresolved_UAP_Report_California-1965.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `e17f6bbdcf28f734` — DOW-UAP-D208, Unresolved UAP Report, California, 1965 — _same agency + same incident_date (8/8/1965); same incident_location (California); matching numeric id 208; filename Levenshtein distance 0_
  - ★★ `8a91112c87333afb` — DOW-UAP-D210, Unresolved UAP Report, California, 1957 — _same incident_location (California); filename Levenshtein distance 5_
  - ★★ `91c156310f4b438a` — DOW-UAP-D211, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 5_
  - ★★ `b3eb75295aabe90f` — DOW-UAP-D212, Unresolved UAP Report, California, 1966 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `43981ff03d1a20cd` — DOW-UAP-D207, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `ba7b99c93f272808` — DOW-UAP-D206, Unresolved UAP Report, California, 1953 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `41b2beb95f631614` — DOW-UAP-D213, Unresolved UAP Report, California, 1949 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `f2ddd70dd412e9a6` — DOW-UAP-D209, Unresolved UAP Report, California, 1955 — _same incident_location (California); filename Levenshtein distance 3_

### `4d1e6bb9817933e2` — DOW-UAP-D256, Project Blue Book Case File, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D256-Project_Blue_Book_Case_File_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `4fad3f3e2c1c02b1` — DOW-UAP-D259, Project Blue Book Case File, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D259-Project_Blue_Book_Case_File_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `5237441ce69474c3` — DOW-UAP-D200, Air Intelligence Information Report, Peru, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D200-Air_Intelligence_Information_Report_Peru-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `78cc379f877a9b6f` — DOW-UAP-D200, Air Intelligence Information Report, Peru, 1957 — _same agency + same incident_date (10/28/1957); same incident_location (Peru); matching numeric id 200; filename Levenshtein distance 0_
  - ★★ `3733c21347b9cf9c` — DOW-UAP-D202, Air Intelligence Information Report, Peru, 1957 — _same incident_location (Peru); filename Levenshtein distance 1_
  - ★ `46b0bdbffa5057ca` — DOW-UAP-D198, Air Intelligence Information Report, Japan, 1957 — _filename Levenshtein distance 8_
  - ★ `9c56a31448466b18` — DOW-UAP-D205, Air Intelligence Information Report, Japan, 1956 — _filename Levenshtein distance 8_
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _filename Levenshtein distance 8_
  - ★ `a174b43c290ec6b8` — DOW-UAP-D199, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 7_
  - ★ `277c4861b2c8f432` — DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 5_
  - ★ `aabeb328d198e646` — DOW-UAP-D191, Air Intelligence Information Report, Texas, 1957 — _filename Levenshtein distance 7_

### `53b2c13d968c20a7` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D183-Correspondence_from_Senator_Harry_Reid_June_24-2009.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same agency + same incident_date (6/24/2009); same incident_location (Washington, D.C.); matching numeric id 183; filename Levenshtein distance 0_
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `560ed76e934fc3cf` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D185-Review_of_AAWSAP_Special_Access_Program_Request_November-2009.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same agency + same incident_date (11/13/2009); same incident_location (Washington, D.C.); matching numeric id 185; filename Levenshtein distance 0_
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `5644ea176ffa7d3f` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D204-Air_Intelligence_Information_Report_Virginia-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same agency + same incident_date (11/6/1957); same incident_location (Virginia); matching numeric id 204; filename Levenshtein distance 0_
  - ★★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 3_
  - ★ `a0af4c515f2652c5` — DOW-UAP-D203, Air Intelligence Information Report, California, 1957 — _filename Levenshtein distance 7_
  - ★ `3733c21347b9cf9c` — DOW-UAP-D202, Air Intelligence Information Report, Peru, 1957 — _filename Levenshtein distance 8_
  - ★ `78cc379f877a9b6f` — DOW-UAP-D200, Air Intelligence Information Report, Peru, 1957 — _filename Levenshtein distance 8_
  - ★ `277c4861b2c8f432` — DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 7_

### `59ff75534541ceba` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `CIA-UAP-D024-Approval_in_Principle_Research_Concerned_with_UFOs-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same agency + same incident_date (Late 1952); same incident_location (Washington, D.C.); matching numeric id 24; filename Levenshtein distance 0_
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `5b981a6a76d7aee2` — FAA-UAP-D012, SkyWatch Incident Report, California, 2024
- new byte_sha256: `unknown…`
- new asset_filename: `FAA-UAP-D012-SkyWatch_Incident_Report_California-2024.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `e17f6bbdcf28f734` — DOW-UAP-D208, Unresolved UAP Report, California, 1965 — _same incident_location (California)_
  - ★ `8a91112c87333afb` — DOW-UAP-D210, Unresolved UAP Report, California, 1957 — _same incident_location (California)_
  - ★ `91c156310f4b438a` — DOW-UAP-D211, Unresolved UAP Report, California, 1956 — _same incident_location (California)_
  - ★ `b3eb75295aabe90f` — DOW-UAP-D212, Unresolved UAP Report, California, 1966 — _same incident_location (California)_
  - ★ `43981ff03d1a20cd` — DOW-UAP-D207, Unresolved UAP Report, California, 1956 — _same incident_location (California)_
  - ★ `ba7b99c93f272808` — DOW-UAP-D206, Unresolved UAP Report, California, 1953 — _same incident_location (California)_
  - ★ `41b2beb95f631614` — DOW-UAP-D213, Unresolved UAP Report, California, 1949 — _same incident_location (California)_
  - ★ `f2ddd70dd412e9a6` — DOW-UAP-D209, Unresolved UAP Report, California, 1955 — _same incident_location (California)_

### `5ded41ba35cfb81a` — DOW-UAP-D202, Air Intelligence Information Report, Peru, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D202-Air_Intelligence_Information_Report_Peru-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `3733c21347b9cf9c` — DOW-UAP-D202, Air Intelligence Information Report, Peru, 1957 — _same agency + same incident_date (11/8/1957); same incident_location (Peru); matching numeric id 202; filename Levenshtein distance 0_
  - ★★ `78cc379f877a9b6f` — DOW-UAP-D200, Air Intelligence Information Report, Peru, 1957 — _same incident_location (Peru); filename Levenshtein distance 1_
  - ★ `46b0bdbffa5057ca` — DOW-UAP-D198, Air Intelligence Information Report, Japan, 1957 — _filename Levenshtein distance 8_
  - ★ `9c56a31448466b18` — DOW-UAP-D205, Air Intelligence Information Report, Japan, 1956 — _filename Levenshtein distance 8_
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _filename Levenshtein distance 8_
  - ★ `a174b43c290ec6b8` — DOW-UAP-D199, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 7_
  - ★ `277c4861b2c8f432` — DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 5_
  - ★ `aabeb328d198e646` — DOW-UAP-D191, Air Intelligence Information Report, Texas, 1957 — _filename Levenshtein distance 7_
  - ★ `40fedc1b5ac50804` — DOW-UAP-D192, Air Intelligence Information Report, Nebraska, 1957 — _filename Levenshtein distance 8_

### `632436ec6e59e1b6` — DOW-UAP-D165, Unresolved Radar Detection, North America, 2023
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D165-Unresolved_Radar_Detection_North_America-2023.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★ `ca4a3d21010eda4b` — DOW-UAP-D165, Unresolved Radar Detection, North America, 2023 — _same incident_location (Western United States); matching numeric id 165; filename Levenshtein distance 0_

### `6629630e75c13a36` — FAA-UAP-D007, SkyWatch Incident Report, Virginia, 2023
- new byte_sha256: `unknown…`
- new asset_filename: `FAA-UAP-D007-SkyWatch_Incident_Report_Virginia-2023.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_

### `663b1884e0978845` — DOW-UAP-D215, Air Intelligence Information Report, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D215-Air_Intelligence_Information_Report_Washington_D.C-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `1112b7dd6ccb2120` — DOW-UAP-D196, Air Intelligence Information Report, Washington, 1957 — _filename Levenshtein distance 8_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `6725cb67436e0bcc` — DOW-UAP-D223, Air Intelligence Information Report, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D223-Air_Intelligence_Information_Report_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `1112b7dd6ccb2120` — DOW-UAP-D196, Air Intelligence Information Report, Washington, 1957 — _filename Levenshtein distance 7_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `67f4064924d9b2ea` — DOW-UAP-D261, Project Blue Book Case File, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D261-Project_Blue_Book_Case_File_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `6a56d9ca33e0d86e` — DOW-UAP-D250, Project Blue Book Case File, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D250-Project_Blue_Book_Case_File_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_

### `709cb75831b06b8d` — DOW-UAP-D234, Flying Object Report, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D234-Flying_Object_Report_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `7346d5c7d994da94` — DOW-UAP-D253, Project Blue Book Case File, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D253-Project_Blue_Book_Case_File_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_

### `74ba46dddb1c0635` — DOW-UAP-D194, Air Intelligence Information Report, New Mexico, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D194-Air_Intelligence_Information_Report_New_Mexico-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `410d4f43f987ebe0` — DOW-UAP-D194, Air Intelligence Information Report, New Mexico, 1957 — _same agency + same incident_date (11/4/1957); same incident_location (New Mexico); matching numeric id 194; filename Levenshtein distance 0_
  - ★★★ `1692a5ac126b1882` — DOW-UAP-D195, Air Intelligence Information Report, New Mexico, 1957 — _same agency + same incident_date (11/4/1957); same incident_location (New Mexico); filename Levenshtein distance 1_
  - ★★ `12fdfdceb484077d` — DOW-UAP-D193, Air Intelligence Information Report, New Mexico, 1957 — _same incident_location (New Mexico); filename Levenshtein distance 1_

### `7786bc783b363997` — DOW-UAP-D210, Unresolved UAP Report, California, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D210_Unresolved_UAP_Report_California-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `8a91112c87333afb` — DOW-UAP-D210, Unresolved UAP Report, California, 1957 — _same agency + same incident_date (12/1/1957); same incident_location (California); matching numeric id 210; filename Levenshtein distance 0_
  - ★★ `e17f6bbdcf28f734` — DOW-UAP-D208, Unresolved UAP Report, California, 1965 — _same incident_location (California); filename Levenshtein distance 5_
  - ★★ `91c156310f4b438a` — DOW-UAP-D211, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 2_
  - ★★ `b3eb75295aabe90f` — DOW-UAP-D212, Unresolved UAP Report, California, 1966 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `43981ff03d1a20cd` — DOW-UAP-D207, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `ba7b99c93f272808` — DOW-UAP-D206, Unresolved UAP Report, California, 1953 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `41b2beb95f631614` — DOW-UAP-D213, Unresolved UAP Report, California, 1949 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `f2ddd70dd412e9a6` — DOW-UAP-D209, Unresolved UAP Report, California, 1955 — _same incident_location (California); filename Levenshtein distance 3_

### `77b85bb717991d6c` — DOW-UAP-D264, Project Blue Book Case File, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D264-Project_Blue_Book_Case_File_Washington_ DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `7a3e7b2ddf6ec315` — DOW-UAP-PR172, General Samford Press Conference, Part 2, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: ``
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `38c1c66ea5d971c9` — DOW-UAP-D172, BAASS Ten-Month Report, July 2009 — _matching numeric id 172_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `7e250f980dbe04bd` — DOW-UAP-D172, BAASS Ten-Month Report, July 2009
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D172-BAASS_Ten_Month_Report_July-2009.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `38c1c66ea5d971c9` — DOW-UAP-D172, BAASS Ten-Month Report, July 2009 — _same agency + same incident_date (7/30/2009); same incident_location (Las Vegas, Nevada); matching numeric id 172; filename Levenshtein distance 0_

### `7e9e515272a733b6` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952
- new byte_sha256: `unknown…`
- new asset_filename: `CIA-UAP-D029-Official_Diary_Entry_on_Flying_Saucers-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same agency + same incident_date (10/28/1952); same incident_location (Washington, D.C.); matching numeric id 29; filename Levenshtein distance 0_
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `824e82661efd9be6` — DOW-UAP-D193, Air Intelligence Information Report, New Mexico, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D193-Air_Intelligence_Information_Report_New_Mexico-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `12fdfdceb484077d` — DOW-UAP-D193, Air Intelligence Information Report, New Mexico, 1957 — _same agency + same incident_date (11/13/1957); same incident_location (New Mexico); matching numeric id 193; filename Levenshtein distance 0_
  - ★★ `1692a5ac126b1882` — DOW-UAP-D195, Air Intelligence Information Report, New Mexico, 1957 — _same incident_location (New Mexico); filename Levenshtein distance 1_
  - ★★ `410d4f43f987ebe0` — DOW-UAP-D194, Air Intelligence Information Report, New Mexico, 1957 — _same incident_location (New Mexico); filename Levenshtein distance 1_

### `8292e7eef49ec47c` — DOW-UAP-D219, Air Intelligence Information Report, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D219- Air_Intelligence_Information_Report_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 4_
  - ★★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 4_

### `83b3d09a7f57df2c` — DOW-UAP-D197, Air Intelligence Information Report, Michigan, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D197-Air_Intelligence_Information_Report_Michigan-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `f4ab0c81beca7768` — DOW-UAP-D197, Air Intelligence Information Report, Michigan, 1957 — _same agency + same incident_date (10/13/1957); same incident_location (Michigan); matching numeric id 197; filename Levenshtein distance 0_
  - ★★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same agency + same incident_date (10/13/1957); filename Levenshtein distance 8_
  - ★ `46b0bdbffa5057ca` — DOW-UAP-D198, Air Intelligence Information Report, Japan, 1957 — _filename Levenshtein distance 7_
  - ★ `a174b43c290ec6b8` — DOW-UAP-D199, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 7_
  - ★ `1112b7dd6ccb2120` — DOW-UAP-D196, Air Intelligence Information Report, Washington, 1957 — _filename Levenshtein distance 7_
  - ★ `aabeb328d198e646` — DOW-UAP-D191, Air Intelligence Information Report, Texas, 1957 — _filename Levenshtein distance 8_

### `83c3cc1c467859ce` — DOW-UAP-D265, Project Blue Book July 1952 File, Folder 1, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D265-Project_Blue_Book_July_1952_File_Folder_1_ Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `85ff4af4c370705d` — DOW-UAP-D209, Unresolved UAP Report, California, 1955
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D209_Unresolved_UAP_Report_California-1955.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `f2ddd70dd412e9a6` — DOW-UAP-D209, Unresolved UAP Report, California, 1955 — _same agency + same incident_date (3/15/1955); same incident_location (California); matching numeric id 209; filename Levenshtein distance 0_
  - ★★ `e17f6bbdcf28f734` — DOW-UAP-D208, Unresolved UAP Report, California, 1965 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `8a91112c87333afb` — DOW-UAP-D210, Unresolved UAP Report, California, 1957 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `91c156310f4b438a` — DOW-UAP-D211, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `b3eb75295aabe90f` — DOW-UAP-D212, Unresolved UAP Report, California, 1966 — _same incident_location (California); filename Levenshtein distance 5_
  - ★★ `43981ff03d1a20cd` — DOW-UAP-D207, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `ba7b99c93f272808` — DOW-UAP-D206, Unresolved UAP Report, California, 1953 — _same incident_location (California); filename Levenshtein distance 2_
  - ★★ `41b2beb95f631614` — DOW-UAP-D213, Unresolved UAP Report, California, 1949 — _same incident_location (California); filename Levenshtein distance 5_

### `86d7a1d863e0aa9c` — DOW-UAP-D192, Air Intelligence Information Report, Nebraska, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D192-Air_Intelligence_Information_Report_Nebraska-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `40fedc1b5ac50804` — DOW-UAP-D192, Air Intelligence Information Report, Nebraska, 1957 — _same agency + same incident_date (11/5/1957); same incident_location (Nebraska); matching numeric id 192; filename Levenshtein distance 0_
  - ★ `46b0bdbffa5057ca` — DOW-UAP-D198, Air Intelligence Information Report, Japan, 1957 — _filename Levenshtein distance 8_
  - ★ `3733c21347b9cf9c` — DOW-UAP-D202, Air Intelligence Information Report, Peru, 1957 — _filename Levenshtein distance 8_
  - ★ `a174b43c290ec6b8` — DOW-UAP-D199, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 7_
  - ★ `aabeb328d198e646` — DOW-UAP-D191, Air Intelligence Information Report, Texas, 1957 — _filename Levenshtein distance 6_

### `875793f99e80eef5` — FAA-UAP-D010, SkyWatch Incident Report, California, 2023
- new byte_sha256: `unknown…`
- new asset_filename: `FAA-UAP-D010-SkyWatch_Incident_Report_California-2023.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `e17f6bbdcf28f734` — DOW-UAP-D208, Unresolved UAP Report, California, 1965 — _same incident_location (California)_
  - ★ `8a91112c87333afb` — DOW-UAP-D210, Unresolved UAP Report, California, 1957 — _same incident_location (California)_
  - ★ `91c156310f4b438a` — DOW-UAP-D211, Unresolved UAP Report, California, 1956 — _same incident_location (California)_
  - ★ `b3eb75295aabe90f` — DOW-UAP-D212, Unresolved UAP Report, California, 1966 — _same incident_location (California)_
  - ★ `43981ff03d1a20cd` — DOW-UAP-D207, Unresolved UAP Report, California, 1956 — _same incident_location (California)_
  - ★ `ba7b99c93f272808` — DOW-UAP-D206, Unresolved UAP Report, California, 1953 — _same incident_location (California)_
  - ★ `41b2beb95f631614` — DOW-UAP-D213, Unresolved UAP Report, California, 1949 — _same incident_location (California)_
  - ★ `f2ddd70dd412e9a6` — DOW-UAP-D209, Unresolved UAP Report, California, 1955 — _same incident_location (California)_

### `8dbfa2ff9b54cd49` — DOW-UAP-D196, Air Intelligence Information Report, Washington, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D196-Air_Intelligence_Information_Report_Washington-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `1112b7dd6ccb2120` — DOW-UAP-D196, Air Intelligence Information Report, Washington, 1957 — _same agency + same incident_date (10/19/1957); same incident_location (Washington); matching numeric id 196; filename Levenshtein distance 0_
  - ★ `f4ab0c81beca7768` — DOW-UAP-D197, Air Intelligence Information Report, Michigan, 1957 — _filename Levenshtein distance 7_

### `8dea6e96b1264f65` — DOW-UAP-D216, Air Intelligence Information Report, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D216- Air_Intelligence_Information_Report_Washington_ DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `1112b7dd6ccb2120` — DOW-UAP-D196, Air Intelligence Information Report, Washington, 1957 — _filename Levenshtein distance 8_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `9058a0beb511042d` — DOW-UAP-D247, Project Blue Book Case File, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D247-Project_Blue_Book_Case_File_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_

### `933cbe3adb3f05f2` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D184-AAWSAP_Talking_Paper_for_Senator_Reid_Engagement_May-2009.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same agency + same incident_date (5/4/2009); same incident_location (Washington, D.C.); matching numeric id 184; filename Levenshtein distance 0_
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_

### `956c075b40eba1d2` — DOW-UAP-D252, Project Blue Book Case File, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D252-Project_Blue_Book_Case_File_Washington_ DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `9857104c43a78005` — DOW-UAP-D211, Unresolved UAP Report, California, 1956
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D211_Unresolved_UAP_Report_California-1956.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `91c156310f4b438a` — DOW-UAP-D211, Unresolved UAP Report, California, 1956 — _same agency + same incident_date (8/21/1956); same incident_location (California); matching numeric id 211; filename Levenshtein distance 0_
  - ★★ `e17f6bbdcf28f734` — DOW-UAP-D208, Unresolved UAP Report, California, 1965 — _same incident_location (California); filename Levenshtein distance 5_
  - ★★ `8a91112c87333afb` — DOW-UAP-D210, Unresolved UAP Report, California, 1957 — _same incident_location (California); filename Levenshtein distance 2_
  - ★★ `b3eb75295aabe90f` — DOW-UAP-D212, Unresolved UAP Report, California, 1966 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `43981ff03d1a20cd` — DOW-UAP-D207, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `ba7b99c93f272808` — DOW-UAP-D206, Unresolved UAP Report, California, 1953 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `41b2beb95f631614` — DOW-UAP-D213, Unresolved UAP Report, California, 1949 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `f2ddd70dd412e9a6` — DOW-UAP-D209, Unresolved UAP Report, California, 1955 — _same incident_location (California); filename Levenshtein distance 3_

### `9c4d434f127e470b` — DOW-UAP-PR171, General Samford Press Conference, Part 1, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: ``
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `9e3f07c8857646ee` — DOW-UAP-D190, Air Intelligence Information Report, Massachusetts, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D190-Air_Intelligence_Information_Report_Massachusetts-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `71634d539b50cb08` — DOW-UAP-D190, Air Intelligence Information Report, Massachusetts, 1957 — _same agency + same incident_date (10/12/1957); same incident_location (Massachusetts); matching numeric id 190; filename Levenshtein distance 0_

### `a63d1432f3acfa26` — DOW-UAP-D232, Flying Object Report, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D232-Flying_Object_Report_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `a9c334944a446503` — DOW-UAP-D258, Project Blue Book Case File, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D258-Project_Blue_Book_Case_File_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `a9ff06eb31aa121d` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers,” 1952
- new byte_sha256: `unknown…`
- new asset_filename: `CIA-UAP-D028-Assessment_of_National_Security_Issues_Relating_to_Flying_Saucers-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same agency + same incident_date (10/13/1952); same incident_location (Washington, D.C.); matching numeric id 28; filename Levenshtein distance 0_
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `ab63d4985044151b` — DOW-UAP-D257, Project Blue Book Case File, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D257-Project_Blue_Book_Case_File_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `b070c32d59e29aea` — DOW-UAP-D213, Unresolved UAP Report, California, 1949
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D213-Unresolved_UAP_Report_California-1949.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `41b2beb95f631614` — DOW-UAP-D213, Unresolved UAP Report, California, 1949 — _same agency + same incident_date (6/17/1949); same incident_location (California); matching numeric id 213; filename Levenshtein distance 0_
  - ★★ `e17f6bbdcf28f734` — DOW-UAP-D208, Unresolved UAP Report, California, 1965 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `8a91112c87333afb` — DOW-UAP-D210, Unresolved UAP Report, California, 1957 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `91c156310f4b438a` — DOW-UAP-D211, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `b3eb75295aabe90f` — DOW-UAP-D212, Unresolved UAP Report, California, 1966 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `43981ff03d1a20cd` — DOW-UAP-D207, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `ba7b99c93f272808` — DOW-UAP-D206, Unresolved UAP Report, California, 1953 — _same incident_location (California); filename Levenshtein distance 5_
  - ★★ `f2ddd70dd412e9a6` — DOW-UAP-D209, Unresolved UAP Report, California, 1955 — _same incident_location (California); filename Levenshtein distance 5_

### `b8368ff5e55cdaf0` — DOW-UAP-D226, Air Intelligence Information Report, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D226-Air_Intelligence_Information_Report_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 3_
  - ★★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 4_

### `bb81ab5c42366f38` — DOW-UAP-D242, Flying Object Report, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D242-Flying_Object_Report_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_

### `bcd18465476c6e16` — DOW-UAP-D207, Unresolved UAP Report, California, 1956
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D207-Unresolved_UAP_Report_California-1956.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `43981ff03d1a20cd` — DOW-UAP-D207, Unresolved UAP Report, California, 1956 — _same agency + same incident_date (8/22/1956); same incident_location (California); matching numeric id 207; filename Levenshtein distance 0_
  - ★★ `e17f6bbdcf28f734` — DOW-UAP-D208, Unresolved UAP Report, California, 1965 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `8a91112c87333afb` — DOW-UAP-D210, Unresolved UAP Report, California, 1957 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `91c156310f4b438a` — DOW-UAP-D211, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `b3eb75295aabe90f` — DOW-UAP-D212, Unresolved UAP Report, California, 1966 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `ba7b99c93f272808` — DOW-UAP-D206, Unresolved UAP Report, California, 1953 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `41b2beb95f631614` — DOW-UAP-D213, Unresolved UAP Report, California, 1949 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `f2ddd70dd412e9a6` — DOW-UAP-D209, Unresolved UAP Report, California, 1955 — _same incident_location (California); filename Levenshtein distance 3_

### `bd97e5a0db2a2060` — DOW-UAP-D267, General Samford Press Conference Transcript, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D267-General_Samford_Press_Conference_Transcript_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `c1bd264ba5e53aa7` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952
- new byte_sha256: `unknown…`
- new asset_filename: `CIA-UAP-D026-Summary_Assessment_of_Flying_Saucers-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same agency + same incident_date (8/1/1952); same incident_location (Washington, D.C.); matching numeric id 26; filename Levenshtein distance 0_
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `ca4f8944ee3d4d22` — DOW-UAP-D214, U.S. Air Force Flying Discs File, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D214-US_Air_Force_Flying_Discs_File-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `ccf0dc3288839eed` — DOW-UAP-PR173, General Samford Press Conference, Part 3, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: ``
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `cdf2768e98015cd8` — DOW-UAP-D266, Project Blue Book July 1952 File, Folder 2, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D266- Project_Blue_Book_July_1952_File_Folder_2_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `d1bb6ae2504a2106` — DOW-UAP-D244, Flying Object Report, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D244-Flying_Object_Report_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_

### `d475abc8d21599f4` — DOW-UAP-D222, Air Intelligence Information Report, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D222-Air_Intelligence_Information_Report_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 3_
  - ★★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 4_

### `d673fa444f67c79f` — DOW-UAP-D254, Project Blue Book Case File, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D254-Project_Blue_Book_Case_File_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_

### `dbe93a98aef60683` — DOW-UAP-D255, Project Blue Book Case File, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D255-Project_Blue_Book_Case_File_Washington_ DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `dd23eb9e136ea38a` — DOW-UAP-D229, Flying Object Report, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D229-Flying_Object_Report_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_

### `ddbbdc2e3f5a747b` — DOW-UAP-D233, Excerpt from USAF UFO Report, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D233-Excerpt_from_USAF_UFO_Report_Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia)_

### `e36a626cd85aa959` — DOW-UAP-D246, Flying Object Report, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D246-Flying_Object_Report_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `e556be5d75f48750` — DOW-UAP-D237, Flying Object Report, Washington, D.C., 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D237-Flying_Object_Report_Washington_DC-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `2c859e85c982478e` — DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 — _same incident_location (Washington, D.C.)_
  - ★ `e19fbb338efc608c` — DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 — _same incident_location (Washington, D.C.)_
  - ★ `3450511c8f84fe3d` — DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 — _same incident_location (Washington, D.C.)_
  - ★ `eb84be089be1d2ad` — DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 — _same incident_location (Washington, D.C.)_
  - ★ `85845b4df2788776` — DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 — _same incident_location (Washington, D.C.)_
  - ★ `02e22fd004affc47` — CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel — _same incident_location (Washington, D.C.)_
  - ★ `0fc485e6efefdd92` — CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `e7fe45b51f32ed87` — CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 — _same incident_location (Washington, D.C.)_
  - ★ `92ae35347234224a` — CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 — _same incident_location (Washington, D.C.)_
  - ★ `82159bfd9c8a37a2` — CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 — _same incident_location (Washington, D.C.)_
  - ★ `87e825d57fc835d5` — DOW-UAP-D182, AAWSAP Statement of Work, August 2008 — _same incident_location (Washington, D.C.)_
  - ★ `fa93265239231a44` — CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers — _same incident_location (Washington, D.C.)_
  - ★ `7b0ca66a91c704d1` — DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 — _same incident_location (Washington, D.C.)_

### `ee59dc931c3c5a32` — DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D201-Air_Intelligence_Information_Report_Iran-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★ `277c4861b2c8f432` — DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 — _same incident_location (Iran); matching numeric id 201; filename Levenshtein distance 0_
  - ★★ `a174b43c290ec6b8` — DOW-UAP-D199, Air Intelligence Information Report, Iran, 1957 — _same incident_location (Iran); filename Levenshtein distance 3_
  - ★ `46b0bdbffa5057ca` — DOW-UAP-D198, Air Intelligence Information Report, Japan, 1957 — _filename Levenshtein distance 6_
  - ★ `9c56a31448466b18` — DOW-UAP-D205, Air Intelligence Information Report, Japan, 1956 — _filename Levenshtein distance 6_
  - ★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _filename Levenshtein distance 7_
  - ★ `3733c21347b9cf9c` — DOW-UAP-D202, Air Intelligence Information Report, Peru, 1957 — _filename Levenshtein distance 5_
  - ★ `78cc379f877a9b6f` — DOW-UAP-D200, Air Intelligence Information Report, Peru, 1957 — _filename Levenshtein distance 5_
  - ★ `aabeb328d198e646` — DOW-UAP-D191, Air Intelligence Information Report, Texas, 1957 — _filename Levenshtein distance 6_

### `eec55b38d442a47b` — DOW-UAP-D206, Unresolved UAP Report, California, 1953
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D206_Unresolved_UAP_Report_California-1953.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `ba7b99c93f272808` — DOW-UAP-D206, Unresolved UAP Report, California, 1953 — _same agency + same incident_date (12/16/1953); same incident_location (California); matching numeric id 206; filename Levenshtein distance 0_
  - ★★ `e17f6bbdcf28f734` — DOW-UAP-D208, Unresolved UAP Report, California, 1965 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `8a91112c87333afb` — DOW-UAP-D210, Unresolved UAP Report, California, 1957 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `91c156310f4b438a` — DOW-UAP-D211, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `b3eb75295aabe90f` — DOW-UAP-D212, Unresolved UAP Report, California, 1966 — _same incident_location (California); filename Levenshtein distance 5_
  - ★★ `43981ff03d1a20cd` — DOW-UAP-D207, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `41b2beb95f631614` — DOW-UAP-D213, Unresolved UAP Report, California, 1949 — _same incident_location (California); filename Levenshtein distance 5_
  - ★★ `f2ddd70dd412e9a6` — DOW-UAP-D209, Unresolved UAP Report, California, 1955 — _same incident_location (California); filename Levenshtein distance 2_

### `f10bcb3062d81418` — DOW-UAP-D220, Air Intelligence Information Report, Maryland, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D220-Air_Intelligence_Information_Report_Maryland-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★ `277c4861b2c8f432` — DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 — _filename Levenshtein distance 8_

### `f1ce486d2d219ba9` — DOW-UAP-D212, Unresolved UAP Report, California, 1966
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D212-Unresolved_UAP_Report_California-1966.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `b3eb75295aabe90f` — DOW-UAP-D212, Unresolved UAP Report, California, 1966 — _same agency + same incident_date (11/30/1966); same incident_location (California); matching numeric id 212; filename Levenshtein distance 0_
  - ★★ `e17f6bbdcf28f734` — DOW-UAP-D208, Unresolved UAP Report, California, 1965 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `8a91112c87333afb` — DOW-UAP-D210, Unresolved UAP Report, California, 1957 — _same incident_location (California); filename Levenshtein distance 4_
  - ★★ `91c156310f4b438a` — DOW-UAP-D211, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `43981ff03d1a20cd` — DOW-UAP-D207, Unresolved UAP Report, California, 1956 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `ba7b99c93f272808` — DOW-UAP-D206, Unresolved UAP Report, California, 1953 — _same incident_location (California); filename Levenshtein distance 5_
  - ★★ `41b2beb95f631614` — DOW-UAP-D213, Unresolved UAP Report, California, 1949 — _same incident_location (California); filename Levenshtein distance 3_
  - ★★ `f2ddd70dd412e9a6` — DOW-UAP-D209, Unresolved UAP Report, California, 1955 — _same incident_location (California); filename Levenshtein distance 5_

### `f4ad2f4ce18e781e` — DOW-UAP-D224, Air Intelligence Information Report, Virginia, 1952
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D224-Air_Intelligence_Information_Report_ Virginia-1952.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★ `c0a0002c885b68f4` — DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 3_
  - ★★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _same incident_location (Virginia); filename Levenshtein distance 5_

### `f834e90fde691f96` — DOW-UAP-D199, Air Intelligence Information Report, Iran, 1957
- new byte_sha256: `unknown…`
- new asset_filename: `DOW-UAP-D199-Air_Intelligence_Information_Report_Iran-1957.pdf`
- candidate matches (ranked by signal strength — more reasons firing = stronger):
  - ★★★★ `a174b43c290ec6b8` — DOW-UAP-D199, Air Intelligence Information Report, Iran, 1957 — _same agency + same incident_date (10/23/1957); same incident_location (Iran); matching numeric id 199; filename Levenshtein distance 0_
  - ★★ `277c4861b2c8f432` — DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 — _same incident_location (Iran); filename Levenshtein distance 3_
  - ★ `46b0bdbffa5057ca` — DOW-UAP-D198, Air Intelligence Information Report, Japan, 1957 — _filename Levenshtein distance 4_
  - ★ `9c56a31448466b18` — DOW-UAP-D205, Air Intelligence Information Report, Japan, 1956 — _filename Levenshtein distance 8_
  - ★ `3733c21347b9cf9c` — DOW-UAP-D202, Air Intelligence Information Report, Peru, 1957 — _filename Levenshtein distance 7_
  - ★ `f4ab0c81beca7768` — DOW-UAP-D197, Air Intelligence Information Report, Michigan, 1957 — _filename Levenshtein distance 7_
  - ★ `78cc379f877a9b6f` — DOW-UAP-D200, Air Intelligence Information Report, Peru, 1957 — _filename Levenshtein distance 7_
  - ★ `aabeb328d198e646` — DOW-UAP-D191, Air Intelligence Information Report, Texas, 1957 — _filename Levenshtein distance 5_
  - ★ `d7fb87e7264437e1` — DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 — _filename Levenshtein distance 7_
  - ★ `40fedc1b5ac50804` — DOW-UAP-D192, Air Intelligence Information Report, Nebraska, 1957 — _filename Levenshtein distance 7_

## Restored — byte-identical to previously preserved (safe)

_None._

## Restored — MODIFIED bytes (POSSIBLE TAMPERING — MANUAL REVIEW REQUIRED)

_None._

## Restored — bytes unknown (no asset_url to verify)

_None._

## Removed upstream (candidates for /removed — or candidate rename sources)

_An old card_id can appear here AND in the Quarantined section's 'candidate matches' list — that's by design while operator review is pending. Once you `--approve-rename <new>=<old>`, that pairing materializes as an alias and the old card_id is no longer a candidate for /removed. The 'candidate rename source for' column shows the reverse view: which quarantined cards (if any) are hypothesized to be this old card's new identity._

| card_id | title | filename | candidate rename source for |
|---|---|---|---|
| `02e22fd004affc47` | CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Rel | `CIA-UAP-D025-Proposal_to_Consider_Psychological_Warfare_Implications_of_UFO_Rela` | ★★★★ `1fba74109e14a796`<br>★ `01462c0ae7ae11fa`<br>★ `09794af6a3bc6a5e`<br>★ `0a239f61280c04b7`<br>★ `1b12388706b102b2`<br>★ `1ea4aa21421ae21a`<br>★ `2336391652e464e7`<br>★ `2614d548abf00afe`<br>★ `283d3e74494d62e9`<br>★ `31142d2382afe7fa`<br>★ `3c1bea102bcf6d3d`<br>★ `3ce8be2bc5df32c5`<br>★ `489b0d2796e42492`<br>★ `4957cfac5bb36849`<br>★ `4d1e6bb9817933e2`<br>★ `4fad3f3e2c1c02b1`<br>★ `53b2c13d968c20a7`<br>★ `560ed76e934fc3cf`<br>★ `59ff75534541ceba`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `67f4064924d9b2ea`<br>★ `709cb75831b06b8d`<br>★ `77b85bb717991d6c`<br>★ `7a3e7b2ddf6ec315`<br>★ `7e9e515272a733b6`<br>★ `83c3cc1c467859ce`<br>★ `8dea6e96b1264f65`<br>★ `933cbe3adb3f05f2`<br>★ `956c075b40eba1d2`<br>★ `9c4d434f127e470b`<br>★ `a63d1432f3acfa26`<br>★ `a9c334944a446503`<br>★ `a9ff06eb31aa121d`<br>★ `ab63d4985044151b`<br>★ `bd97e5a0db2a2060`<br>★ `c1bd264ba5e53aa7`<br>★ `ca4f8944ee3d4d22`<br>★ `ccf0dc3288839eed`<br>★ `cdf2768e98015cd8`<br>★ `dbe93a98aef60683`<br>★ `e36a626cd85aa959`<br>★ `e556be5d75f48750` |
| `0fc485e6efefdd92` | CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 | `CIA-UAP-D029-Official_Diary_Entry_on_Flying_Saucers-1952.pdf` | ★★★★ `7e9e515272a733b6`<br>★ `01462c0ae7ae11fa`<br>★ `09794af6a3bc6a5e`<br>★ `0a239f61280c04b7`<br>★ `1b12388706b102b2`<br>★ `1ea4aa21421ae21a`<br>★ `1fba74109e14a796`<br>★ `2336391652e464e7`<br>★ `2614d548abf00afe`<br>★ `283d3e74494d62e9`<br>★ `31142d2382afe7fa`<br>★ `3c1bea102bcf6d3d`<br>★ `3ce8be2bc5df32c5`<br>★ `489b0d2796e42492`<br>★ `4957cfac5bb36849`<br>★ `4d1e6bb9817933e2`<br>★ `4fad3f3e2c1c02b1`<br>★ `53b2c13d968c20a7`<br>★ `560ed76e934fc3cf`<br>★ `59ff75534541ceba`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `67f4064924d9b2ea`<br>★ `709cb75831b06b8d`<br>★ `77b85bb717991d6c`<br>★ `7a3e7b2ddf6ec315`<br>★ `83c3cc1c467859ce`<br>★ `8dea6e96b1264f65`<br>★ `933cbe3adb3f05f2`<br>★ `956c075b40eba1d2`<br>★ `9c4d434f127e470b`<br>★ `a63d1432f3acfa26`<br>★ `a9c334944a446503`<br>★ `a9ff06eb31aa121d`<br>★ `ab63d4985044151b`<br>★ `bd97e5a0db2a2060`<br>★ `c1bd264ba5e53aa7`<br>★ `ca4f8944ee3d4d22`<br>★ `ccf0dc3288839eed`<br>★ `cdf2768e98015cd8`<br>★ `dbe93a98aef60683`<br>★ `e36a626cd85aa959`<br>★ `e556be5d75f48750` |
| `1112b7dd6ccb2120` | DOW-UAP-D196, Air Intelligence Information Report, Washington, 1957 | `DOW-UAP-D196-Air_Intelligence_Information_Report_Washington-1957.pdf` | ★★★★ `8dbfa2ff9b54cd49`<br>★ `099642ffe944f07a`<br>★ `1b12388706b102b2`<br>★ `218d3c1b9029790f`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `83b3d09a7f57df2c`<br>★ `8dea6e96b1264f65` |
| `12fdfdceb484077d` | DOW-UAP-D193, Air Intelligence Information Report, New Mexico, 1957 | `DOW-UAP-D193-Air_Intelligence_Information_Report_New_Mexico-1957.pdf` | ★★★★ `824e82661efd9be6`<br>★★ `1a6803789389d94c`<br>★★ `74ba46dddb1c0635` |
| `1692a5ac126b1882` | DOW-UAP-D195, Air Intelligence Information Report, New Mexico, 1957 | `DOW-UAP-D195-Air_Intelligence_Information_Report_New_Mexico-1957.pdf` | ★★★★ `1a6803789389d94c`<br>★★★ `74ba46dddb1c0635`<br>★★ `824e82661efd9be6` |
| `277c4861b2c8f432` | DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 | `DOW-UAP-D201-Air_Intelligence_Information_Report_Iran-1957.pdf` | ★★★ `ee59dc931c3c5a32`<br>★★ `f834e90fde691f96`<br>★ `150bb8c9ec2ec4ef`<br>★ `2bec7c552fdf002a`<br>★ `3744fffef738d748`<br>★ `37c98c6519fe820e`<br>★ `3beb47c1e8fe2766`<br>★ `5237441ce69474c3`<br>★ `5644ea176ffa7d3f`<br>★ `5ded41ba35cfb81a`<br>★ `f10bcb3062d81418` |
| `2c859e85c982478e` | DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 | `DOW-UAP-D188-Review_of_AAWSAP_Contract_Deliverables_October-2009.pdf` | ★★★★ `489b0d2796e42492`<br>★ `01462c0ae7ae11fa`<br>★ `09794af6a3bc6a5e`<br>★ `0a239f61280c04b7`<br>★ `1b12388706b102b2`<br>★ `1ea4aa21421ae21a`<br>★ `1fba74109e14a796`<br>★ `2336391652e464e7`<br>★ `2614d548abf00afe`<br>★ `283d3e74494d62e9`<br>★ `31142d2382afe7fa`<br>★ `3c1bea102bcf6d3d`<br>★ `3ce8be2bc5df32c5`<br>★ `4957cfac5bb36849`<br>★ `4d1e6bb9817933e2`<br>★ `4fad3f3e2c1c02b1`<br>★ `53b2c13d968c20a7`<br>★ `560ed76e934fc3cf`<br>★ `59ff75534541ceba`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `67f4064924d9b2ea`<br>★ `709cb75831b06b8d`<br>★ `77b85bb717991d6c`<br>★ `7a3e7b2ddf6ec315`<br>★ `7e9e515272a733b6`<br>★ `83c3cc1c467859ce`<br>★ `8dea6e96b1264f65`<br>★ `933cbe3adb3f05f2`<br>★ `956c075b40eba1d2`<br>★ `9c4d434f127e470b`<br>★ `a63d1432f3acfa26`<br>★ `a9c334944a446503`<br>★ `a9ff06eb31aa121d`<br>★ `ab63d4985044151b`<br>★ `bd97e5a0db2a2060`<br>★ `c1bd264ba5e53aa7`<br>★ `ca4f8944ee3d4d22`<br>★ `ccf0dc3288839eed`<br>★ `cdf2768e98015cd8`<br>★ `dbe93a98aef60683`<br>★ `e36a626cd85aa959`<br>★ `e556be5d75f48750` |
| `3450511c8f84fe3d` | DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 | `DOW-UAP-D183-Correspondence_from_Senator_Harry_Reid_June_24-2009.pdf` | ★★★★ `53b2c13d968c20a7`<br>★ `01462c0ae7ae11fa`<br>★ `09794af6a3bc6a5e`<br>★ `0a239f61280c04b7`<br>★ `1b12388706b102b2`<br>★ `1ea4aa21421ae21a`<br>★ `1fba74109e14a796`<br>★ `2336391652e464e7`<br>★ `2614d548abf00afe`<br>★ `283d3e74494d62e9`<br>★ `31142d2382afe7fa`<br>★ `3c1bea102bcf6d3d`<br>★ `3ce8be2bc5df32c5`<br>★ `489b0d2796e42492`<br>★ `4957cfac5bb36849`<br>★ `4d1e6bb9817933e2`<br>★ `4fad3f3e2c1c02b1`<br>★ `560ed76e934fc3cf`<br>★ `59ff75534541ceba`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `67f4064924d9b2ea`<br>★ `709cb75831b06b8d`<br>★ `77b85bb717991d6c`<br>★ `7a3e7b2ddf6ec315`<br>★ `7e9e515272a733b6`<br>★ `83c3cc1c467859ce`<br>★ `8dea6e96b1264f65`<br>★ `933cbe3adb3f05f2`<br>★ `956c075b40eba1d2`<br>★ `9c4d434f127e470b`<br>★ `a63d1432f3acfa26`<br>★ `a9c334944a446503`<br>★ `a9ff06eb31aa121d`<br>★ `ab63d4985044151b`<br>★ `bd97e5a0db2a2060`<br>★ `c1bd264ba5e53aa7`<br>★ `ca4f8944ee3d4d22`<br>★ `ccf0dc3288839eed`<br>★ `cdf2768e98015cd8`<br>★ `dbe93a98aef60683`<br>★ `e36a626cd85aa959`<br>★ `e556be5d75f48750` |
| `3733c21347b9cf9c` | DOW-UAP-D202, Air Intelligence Information Report, Peru, 1957 | `DOW-UAP-D202-Air_Intelligence_Information_Report_Peru-1957.pdf` | ★★★★ `5ded41ba35cfb81a`<br>★★ `5237441ce69474c3`<br>★ `150bb8c9ec2ec4ef`<br>★ `2bec7c552fdf002a`<br>★ `37c98c6519fe820e`<br>★ `5644ea176ffa7d3f`<br>★ `86d7a1d863e0aa9c`<br>★ `ee59dc931c3c5a32`<br>★ `f834e90fde691f96` |
| `38c1c66ea5d971c9` | DOW-UAP-D172, BAASS Ten-Month Report, July 2009 | `DOW-UAP-D172-BAASS_Ten_Month_Report_July-2009.pdf` | ★★★★ `7e250f980dbe04bd`<br>★ `7a3e7b2ddf6ec315` |
| `40fedc1b5ac50804` | DOW-UAP-D192, Air Intelligence Information Report, Nebraska, 1957 | `DOW-UAP-D192-Air_Intelligence_Information_Report_Nebraska-1957.pdf` | ★★★★ `86d7a1d863e0aa9c`<br>★ `150bb8c9ec2ec4ef`<br>★ `37c98c6519fe820e`<br>★ `5ded41ba35cfb81a`<br>★ `f834e90fde691f96` |
| `410d4f43f987ebe0` | DOW-UAP-D194, Air Intelligence Information Report, New Mexico, 1957 | `DOW-UAP-D194-Air_Intelligence_Information_Report_New_Mexico-1957.pdf` | ★★★★ `74ba46dddb1c0635`<br>★★★ `1a6803789389d94c`<br>★★ `824e82661efd9be6` |
| `41b2beb95f631614` | DOW-UAP-D213, Unresolved UAP Report, California, 1949 | `DOW-UAP-D213-Unresolved_UAP_Report_California-1949.pdf` | ★★★★ `b070c32d59e29aea`<br>★★ `49db6ad32f03b3d2`<br>★★ `7786bc783b363997`<br>★★ `85ff4af4c370705d`<br>★★ `9857104c43a78005`<br>★★ `bcd18465476c6e16`<br>★★ `eec55b38d442a47b`<br>★★ `f1ce486d2d219ba9`<br>★ `5b981a6a76d7aee2`<br>★ `875793f99e80eef5` |
| `43981ff03d1a20cd` | DOW-UAP-D207, Unresolved UAP Report, California, 1956 | `DOW-UAP-D207-Unresolved_UAP_Report_California-1956.pdf` | ★★★★ `bcd18465476c6e16`<br>★★ `49db6ad32f03b3d2`<br>★★ `7786bc783b363997`<br>★★ `85ff4af4c370705d`<br>★★ `9857104c43a78005`<br>★★ `b070c32d59e29aea`<br>★★ `eec55b38d442a47b`<br>★★ `f1ce486d2d219ba9`<br>★ `5b981a6a76d7aee2`<br>★ `875793f99e80eef5` |
| `46b0bdbffa5057ca` | DOW-UAP-D198, Air Intelligence Information Report, Japan, 1957 | `DOW-UAP-D198-Air_Intelligence_Information_Report_Japan-1957.pdf` | ★★★★ `150bb8c9ec2ec4ef`<br>★★ `2bec7c552fdf002a`<br>★ `37c98c6519fe820e`<br>★ `3beb47c1e8fe2766`<br>★ `5237441ce69474c3`<br>★ `5ded41ba35cfb81a`<br>★ `83b3d09a7f57df2c`<br>★ `86d7a1d863e0aa9c`<br>★ `ee59dc931c3c5a32`<br>★ `f834e90fde691f96` |
| `71634d539b50cb08` | DOW-UAP-D190, Air Intelligence Information Report, Massachusetts, 1957 | `DOW-UAP-D190-Air_Intelligence_Information_Report_Massachusetts-1957.pdf` | ★★★★ `9e3f07c8857646ee` |
| `78cc379f877a9b6f` | DOW-UAP-D200, Air Intelligence Information Report, Peru, 1957 | `DOW-UAP-D200-Air_Intelligence_Information_Report_Peru-1957.pdf` | ★★★★ `5237441ce69474c3`<br>★★ `5ded41ba35cfb81a`<br>★ `150bb8c9ec2ec4ef`<br>★ `2bec7c552fdf002a`<br>★ `37c98c6519fe820e`<br>★ `5644ea176ffa7d3f`<br>★ `ee59dc931c3c5a32`<br>★ `f834e90fde691f96` |
| `7b0ca66a91c704d1` | DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 | `DOW-UAP-D184-AAWSAP_Talking_Paper_for_Senator_Reid_Engagement_May-2009.pdf` | ★★★★ `933cbe3adb3f05f2`<br>★ `01462c0ae7ae11fa`<br>★ `09794af6a3bc6a5e`<br>★ `0a239f61280c04b7`<br>★ `1b12388706b102b2`<br>★ `1ea4aa21421ae21a`<br>★ `1fba74109e14a796`<br>★ `2336391652e464e7`<br>★ `2614d548abf00afe`<br>★ `283d3e74494d62e9`<br>★ `31142d2382afe7fa`<br>★ `3c1bea102bcf6d3d`<br>★ `3ce8be2bc5df32c5`<br>★ `489b0d2796e42492`<br>★ `4957cfac5bb36849`<br>★ `4d1e6bb9817933e2`<br>★ `4fad3f3e2c1c02b1`<br>★ `53b2c13d968c20a7`<br>★ `560ed76e934fc3cf`<br>★ `59ff75534541ceba`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `67f4064924d9b2ea`<br>★ `709cb75831b06b8d`<br>★ `77b85bb717991d6c`<br>★ `7a3e7b2ddf6ec315`<br>★ `7e9e515272a733b6`<br>★ `83c3cc1c467859ce`<br>★ `8dea6e96b1264f65`<br>★ `956c075b40eba1d2`<br>★ `9c4d434f127e470b`<br>★ `a63d1432f3acfa26`<br>★ `a9c334944a446503`<br>★ `a9ff06eb31aa121d`<br>★ `ab63d4985044151b`<br>★ `bd97e5a0db2a2060`<br>★ `c1bd264ba5e53aa7`<br>★ `ca4f8944ee3d4d22`<br>★ `ccf0dc3288839eed`<br>★ `cdf2768e98015cd8`<br>★ `dbe93a98aef60683`<br>★ `e36a626cd85aa959`<br>★ `e556be5d75f48750` |
| `82159bfd9c8a37a2` | CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 19 | `CIA-UAP-D027-Office_of_Scientific_Intelligence_Briefing_on_Flying_Saucers-1952.p` | ★★★★ `283d3e74494d62e9`<br>★ `01462c0ae7ae11fa`<br>★ `09794af6a3bc6a5e`<br>★ `0a239f61280c04b7`<br>★ `1b12388706b102b2`<br>★ `1ea4aa21421ae21a`<br>★ `1fba74109e14a796`<br>★ `2336391652e464e7`<br>★ `2614d548abf00afe`<br>★ `31142d2382afe7fa`<br>★ `3c1bea102bcf6d3d`<br>★ `3ce8be2bc5df32c5`<br>★ `489b0d2796e42492`<br>★ `4957cfac5bb36849`<br>★ `4d1e6bb9817933e2`<br>★ `4fad3f3e2c1c02b1`<br>★ `53b2c13d968c20a7`<br>★ `560ed76e934fc3cf`<br>★ `59ff75534541ceba`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `67f4064924d9b2ea`<br>★ `709cb75831b06b8d`<br>★ `77b85bb717991d6c`<br>★ `7a3e7b2ddf6ec315`<br>★ `7e9e515272a733b6`<br>★ `83c3cc1c467859ce`<br>★ `8dea6e96b1264f65`<br>★ `933cbe3adb3f05f2`<br>★ `956c075b40eba1d2`<br>★ `9c4d434f127e470b`<br>★ `a63d1432f3acfa26`<br>★ `a9c334944a446503`<br>★ `a9ff06eb31aa121d`<br>★ `ab63d4985044151b`<br>★ `bd97e5a0db2a2060`<br>★ `c1bd264ba5e53aa7`<br>★ `ca4f8944ee3d4d22`<br>★ `ccf0dc3288839eed`<br>★ `cdf2768e98015cd8`<br>★ `dbe93a98aef60683`<br>★ `e36a626cd85aa959`<br>★ `e556be5d75f48750` |
| `85845b4df2788776` | DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 | `DOW-UAP-D185-Review_of_AAWSAP_Special_Access_Program_Request_November-2009.pdf` | ★★★★ `560ed76e934fc3cf`<br>★ `01462c0ae7ae11fa`<br>★ `09794af6a3bc6a5e`<br>★ `0a239f61280c04b7`<br>★ `1b12388706b102b2`<br>★ `1ea4aa21421ae21a`<br>★ `1fba74109e14a796`<br>★ `2336391652e464e7`<br>★ `2614d548abf00afe`<br>★ `283d3e74494d62e9`<br>★ `31142d2382afe7fa`<br>★ `3c1bea102bcf6d3d`<br>★ `3ce8be2bc5df32c5`<br>★ `489b0d2796e42492`<br>★ `4957cfac5bb36849`<br>★ `4d1e6bb9817933e2`<br>★ `4fad3f3e2c1c02b1`<br>★ `53b2c13d968c20a7`<br>★ `59ff75534541ceba`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `67f4064924d9b2ea`<br>★ `709cb75831b06b8d`<br>★ `77b85bb717991d6c`<br>★ `7a3e7b2ddf6ec315`<br>★ `7e9e515272a733b6`<br>★ `83c3cc1c467859ce`<br>★ `8dea6e96b1264f65`<br>★ `933cbe3adb3f05f2`<br>★ `956c075b40eba1d2`<br>★ `9c4d434f127e470b`<br>★ `a63d1432f3acfa26`<br>★ `a9c334944a446503`<br>★ `a9ff06eb31aa121d`<br>★ `ab63d4985044151b`<br>★ `bd97e5a0db2a2060`<br>★ `c1bd264ba5e53aa7`<br>★ `ca4f8944ee3d4d22`<br>★ `ccf0dc3288839eed`<br>★ `cdf2768e98015cd8`<br>★ `dbe93a98aef60683`<br>★ `e36a626cd85aa959`<br>★ `e556be5d75f48750` |
| `87e825d57fc835d5` | DOW-UAP-D182, AAWSAP Statement of Work, August 2008 | `DOW-UAP-D182-AAWSAP_Statement_of_Work_August-2008.pdf` | ★★★★ `1ea4aa21421ae21a`<br>★ `01462c0ae7ae11fa`<br>★ `09794af6a3bc6a5e`<br>★ `0a239f61280c04b7`<br>★ `1b12388706b102b2`<br>★ `1fba74109e14a796`<br>★ `2336391652e464e7`<br>★ `2614d548abf00afe`<br>★ `283d3e74494d62e9`<br>★ `31142d2382afe7fa`<br>★ `3c1bea102bcf6d3d`<br>★ `3ce8be2bc5df32c5`<br>★ `489b0d2796e42492`<br>★ `4957cfac5bb36849`<br>★ `4d1e6bb9817933e2`<br>★ `4fad3f3e2c1c02b1`<br>★ `53b2c13d968c20a7`<br>★ `560ed76e934fc3cf`<br>★ `59ff75534541ceba`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `67f4064924d9b2ea`<br>★ `709cb75831b06b8d`<br>★ `77b85bb717991d6c`<br>★ `7a3e7b2ddf6ec315`<br>★ `7e9e515272a733b6`<br>★ `83c3cc1c467859ce`<br>★ `8dea6e96b1264f65`<br>★ `933cbe3adb3f05f2`<br>★ `956c075b40eba1d2`<br>★ `9c4d434f127e470b`<br>★ `a63d1432f3acfa26`<br>★ `a9c334944a446503`<br>★ `a9ff06eb31aa121d`<br>★ `ab63d4985044151b`<br>★ `bd97e5a0db2a2060`<br>★ `c1bd264ba5e53aa7`<br>★ `ca4f8944ee3d4d22`<br>★ `ccf0dc3288839eed`<br>★ `cdf2768e98015cd8`<br>★ `dbe93a98aef60683`<br>★ `e36a626cd85aa959`<br>★ `e556be5d75f48750` |
| `8a91112c87333afb` | DOW-UAP-D210, Unresolved UAP Report, California, 1957 | `DOW-UAP-D210_Unresolved_UAP_Report_California-1957.pdf` | ★★★★ `7786bc783b363997`<br>★★ `49db6ad32f03b3d2`<br>★★ `85ff4af4c370705d`<br>★★ `9857104c43a78005`<br>★★ `b070c32d59e29aea`<br>★★ `bcd18465476c6e16`<br>★★ `eec55b38d442a47b`<br>★★ `f1ce486d2d219ba9`<br>★ `5b981a6a76d7aee2`<br>★ `875793f99e80eef5` |
| `91c156310f4b438a` | DOW-UAP-D211, Unresolved UAP Report, California, 1956 | `DOW-UAP-D211_Unresolved_UAP_Report_California-1956.pdf` | ★★★★ `9857104c43a78005`<br>★★ `49db6ad32f03b3d2`<br>★★ `7786bc783b363997`<br>★★ `85ff4af4c370705d`<br>★★ `b070c32d59e29aea`<br>★★ `bcd18465476c6e16`<br>★★ `eec55b38d442a47b`<br>★★ `f1ce486d2d219ba9`<br>★ `5b981a6a76d7aee2`<br>★ `875793f99e80eef5` |
| `92ae35347234224a` | CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 | `CIA-UAP-D026-Summary_Assessment_of_Flying_Saucers-1952.pdf` | ★★★★ `c1bd264ba5e53aa7`<br>★ `01462c0ae7ae11fa`<br>★ `09794af6a3bc6a5e`<br>★ `0a239f61280c04b7`<br>★ `1b12388706b102b2`<br>★ `1ea4aa21421ae21a`<br>★ `1fba74109e14a796`<br>★ `2336391652e464e7`<br>★ `2614d548abf00afe`<br>★ `283d3e74494d62e9`<br>★ `31142d2382afe7fa`<br>★ `3c1bea102bcf6d3d`<br>★ `3ce8be2bc5df32c5`<br>★ `489b0d2796e42492`<br>★ `4957cfac5bb36849`<br>★ `4d1e6bb9817933e2`<br>★ `4fad3f3e2c1c02b1`<br>★ `53b2c13d968c20a7`<br>★ `560ed76e934fc3cf`<br>★ `59ff75534541ceba`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `67f4064924d9b2ea`<br>★ `709cb75831b06b8d`<br>★ `77b85bb717991d6c`<br>★ `7a3e7b2ddf6ec315`<br>★ `7e9e515272a733b6`<br>★ `83c3cc1c467859ce`<br>★ `8dea6e96b1264f65`<br>★ `933cbe3adb3f05f2`<br>★ `956c075b40eba1d2`<br>★ `9c4d434f127e470b`<br>★ `a63d1432f3acfa26`<br>★ `a9c334944a446503`<br>★ `a9ff06eb31aa121d`<br>★ `ab63d4985044151b`<br>★ `bd97e5a0db2a2060`<br>★ `ca4f8944ee3d4d22`<br>★ `ccf0dc3288839eed`<br>★ `cdf2768e98015cd8`<br>★ `dbe93a98aef60683`<br>★ `e36a626cd85aa959`<br>★ `e556be5d75f48750` |
| `9c56a31448466b18` | DOW-UAP-D205, Air Intelligence Information Report, Japan, 1956 | `DOW-UAP-D205_Air_Intelligence_Information_Report_Japan-1956.pdf` | ★★★★ `2bec7c552fdf002a`<br>★★ `150bb8c9ec2ec4ef`<br>★ `5237441ce69474c3`<br>★ `5ded41ba35cfb81a`<br>★ `ee59dc931c3c5a32`<br>★ `f834e90fde691f96` |
| `a0af4c515f2652c5` | DOW-UAP-D203, Air Intelligence Information Report, California, 1957 | `DOW-UAP-D203-Air_Intelligence_Information_Report_California-1957.pdf` | ★★★★ `3b15eee7e4ab2adf`<br>★ `5644ea176ffa7d3f` |
| `a174b43c290ec6b8` | DOW-UAP-D199, Air Intelligence Information Report, Iran, 1957 | `DOW-UAP-D199-Air_Intelligence_Information_Report_Iran-1957.pdf` | ★★★★ `f834e90fde691f96`<br>★★ `ee59dc931c3c5a32`<br>★ `150bb8c9ec2ec4ef`<br>★ `2bec7c552fdf002a`<br>★ `2bf3cd0066c4d9f1`<br>★ `37c98c6519fe820e`<br>★ `5237441ce69474c3`<br>★ `5ded41ba35cfb81a`<br>★ `83b3d09a7f57df2c`<br>★ `86d7a1d863e0aa9c` |
| `aabeb328d198e646` | DOW-UAP-D191, Air Intelligence Information Report, Texas, 1957 | `DOW-UAP-D191-Air_Intelligence_Information_Report_Texas-1957.pdf` | ★★★★ `37c98c6519fe820e`<br>★ `150bb8c9ec2ec4ef`<br>★ `5237441ce69474c3`<br>★ `5ded41ba35cfb81a`<br>★ `83b3d09a7f57df2c`<br>★ `86d7a1d863e0aa9c`<br>★ `ee59dc931c3c5a32`<br>★ `f834e90fde691f96` |
| `b3eb75295aabe90f` | DOW-UAP-D212, Unresolved UAP Report, California, 1966 | `DOW-UAP-D212-Unresolved_UAP_Report_California-1966.pdf` | ★★★★ `f1ce486d2d219ba9`<br>★★ `49db6ad32f03b3d2`<br>★★ `7786bc783b363997`<br>★★ `85ff4af4c370705d`<br>★★ `9857104c43a78005`<br>★★ `b070c32d59e29aea`<br>★★ `bcd18465476c6e16`<br>★★ `eec55b38d442a47b`<br>★ `5b981a6a76d7aee2`<br>★ `875793f99e80eef5` |
| `ba7b99c93f272808` | DOW-UAP-D206, Unresolved UAP Report, California, 1953 | `DOW-UAP-D206_Unresolved_UAP_Report_California-1953.pdf` | ★★★★ `eec55b38d442a47b`<br>★★ `49db6ad32f03b3d2`<br>★★ `7786bc783b363997`<br>★★ `85ff4af4c370705d`<br>★★ `9857104c43a78005`<br>★★ `b070c32d59e29aea`<br>★★ `bcd18465476c6e16`<br>★★ `f1ce486d2d219ba9`<br>★ `5b981a6a76d7aee2`<br>★ `875793f99e80eef5` |
| `c0a0002c885b68f4` | DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 | `DOW-UAP-D204-Air_Intelligence_Information_Report_Virginia-1957.pdf` | ★★★★ `5644ea176ffa7d3f`<br>★★ `2bf3cd0066c4d9f1`<br>★★ `3744fffef738d748`<br>★★ `46980e5cb2dd5ca8`<br>★★ `8292e7eef49ec47c`<br>★★ `b8368ff5e55cdaf0`<br>★★ `d475abc8d21599f4`<br>★★ `f4ad2f4ce18e781e`<br>★ `118cdf31795e8688`<br>★ `19f8d58d2610e47d`<br>★ `1cbb3faf45fde18c`<br>★ `261728141373c200`<br>★ `35dd9f7cf7d7cb3f`<br>★ `3b15eee7e4ab2adf`<br>★ `5237441ce69474c3`<br>★ `5ded41ba35cfb81a`<br>★ `6629630e75c13a36`<br>★ `6a56d9ca33e0d86e`<br>★ `7346d5c7d994da94`<br>★ `9058a0beb511042d`<br>★ `bb81ab5c42366f38`<br>★ `d1bb6ae2504a2106`<br>★ `d673fa444f67c79f`<br>★ `dd23eb9e136ea38a`<br>★ `ddbbdc2e3f5a747b`<br>★ `ee59dc931c3c5a32` |
| `ca4a3d21010eda4b` | DOW-UAP-D165, Unresolved Radar Detection, North America, 2023 | `DOW-UAP-D165-Unresolved_Radar_Detection_North_America-2023.pdf` | ★★★ `632436ec6e59e1b6` |
| `d7fb87e7264437e1` | DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 | `DOW-UAP-D189-Air_Intelligence_Information_Report_Virginia-1957.pdf` | ★★★★ `2bf3cd0066c4d9f1`<br>★★ `3744fffef738d748`<br>★★ `46980e5cb2dd5ca8`<br>★★ `5644ea176ffa7d3f`<br>★★ `8292e7eef49ec47c`<br>★★ `83b3d09a7f57df2c`<br>★★ `b8368ff5e55cdaf0`<br>★★ `d475abc8d21599f4`<br>★★ `f4ad2f4ce18e781e`<br>★ `118cdf31795e8688`<br>★ `19f8d58d2610e47d`<br>★ `1cbb3faf45fde18c`<br>★ `261728141373c200`<br>★ `35dd9f7cf7d7cb3f`<br>★ `6629630e75c13a36`<br>★ `6a56d9ca33e0d86e`<br>★ `7346d5c7d994da94`<br>★ `9058a0beb511042d`<br>★ `bb81ab5c42366f38`<br>★ `d1bb6ae2504a2106`<br>★ `d673fa444f67c79f`<br>★ `dd23eb9e136ea38a`<br>★ `ddbbdc2e3f5a747b`<br>★ `f834e90fde691f96` |
| `e17f6bbdcf28f734` | DOW-UAP-D208, Unresolved UAP Report, California, 1965 | `DOW-UAP-D208-Unresolved_UAP_Report_California-1965.pdf` | ★★★★ `49db6ad32f03b3d2`<br>★★ `7786bc783b363997`<br>★★ `85ff4af4c370705d`<br>★★ `9857104c43a78005`<br>★★ `b070c32d59e29aea`<br>★★ `bcd18465476c6e16`<br>★★ `eec55b38d442a47b`<br>★★ `f1ce486d2d219ba9`<br>★ `5b981a6a76d7aee2`<br>★ `875793f99e80eef5` |
| `e19fbb338efc608c` | DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 | `DOW-UAP-D186-DIA_Information_Memorandum_on_AATIP_AAWSAP_December-2010.pdf` | ★★★ `2614d548abf00afe`<br>★ `01462c0ae7ae11fa`<br>★ `09794af6a3bc6a5e`<br>★ `0a239f61280c04b7`<br>★ `1b12388706b102b2`<br>★ `1ea4aa21421ae21a`<br>★ `1fba74109e14a796`<br>★ `2336391652e464e7`<br>★ `283d3e74494d62e9`<br>★ `31142d2382afe7fa`<br>★ `3c1bea102bcf6d3d`<br>★ `3ce8be2bc5df32c5`<br>★ `489b0d2796e42492`<br>★ `4957cfac5bb36849`<br>★ `4d1e6bb9817933e2`<br>★ `4fad3f3e2c1c02b1`<br>★ `53b2c13d968c20a7`<br>★ `560ed76e934fc3cf`<br>★ `59ff75534541ceba`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `67f4064924d9b2ea`<br>★ `709cb75831b06b8d`<br>★ `77b85bb717991d6c`<br>★ `7a3e7b2ddf6ec315`<br>★ `7e9e515272a733b6`<br>★ `83c3cc1c467859ce`<br>★ `8dea6e96b1264f65`<br>★ `933cbe3adb3f05f2`<br>★ `956c075b40eba1d2`<br>★ `9c4d434f127e470b`<br>★ `a63d1432f3acfa26`<br>★ `a9c334944a446503`<br>★ `a9ff06eb31aa121d`<br>★ `ab63d4985044151b`<br>★ `bd97e5a0db2a2060`<br>★ `c1bd264ba5e53aa7`<br>★ `ca4f8944ee3d4d22`<br>★ `ccf0dc3288839eed`<br>★ `cdf2768e98015cd8`<br>★ `dbe93a98aef60683`<br>★ `e36a626cd85aa959`<br>★ `e556be5d75f48750` |
| `e7fe45b51f32ed87` | CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 | `CIA-UAP-D024-Approval_in_Principle_Research_Concerned_with_UFOs-1952.pdf` | ★★★★ `59ff75534541ceba`<br>★ `01462c0ae7ae11fa`<br>★ `09794af6a3bc6a5e`<br>★ `0a239f61280c04b7`<br>★ `1b12388706b102b2`<br>★ `1ea4aa21421ae21a`<br>★ `1fba74109e14a796`<br>★ `2336391652e464e7`<br>★ `2614d548abf00afe`<br>★ `283d3e74494d62e9`<br>★ `31142d2382afe7fa`<br>★ `3c1bea102bcf6d3d`<br>★ `3ce8be2bc5df32c5`<br>★ `489b0d2796e42492`<br>★ `4957cfac5bb36849`<br>★ `4d1e6bb9817933e2`<br>★ `4fad3f3e2c1c02b1`<br>★ `53b2c13d968c20a7`<br>★ `560ed76e934fc3cf`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `67f4064924d9b2ea`<br>★ `709cb75831b06b8d`<br>★ `77b85bb717991d6c`<br>★ `7a3e7b2ddf6ec315`<br>★ `7e9e515272a733b6`<br>★ `83c3cc1c467859ce`<br>★ `8dea6e96b1264f65`<br>★ `933cbe3adb3f05f2`<br>★ `956c075b40eba1d2`<br>★ `9c4d434f127e470b`<br>★ `a63d1432f3acfa26`<br>★ `a9c334944a446503`<br>★ `a9ff06eb31aa121d`<br>★ `ab63d4985044151b`<br>★ `bd97e5a0db2a2060`<br>★ `c1bd264ba5e53aa7`<br>★ `ca4f8944ee3d4d22`<br>★ `ccf0dc3288839eed`<br>★ `cdf2768e98015cd8`<br>★ `dbe93a98aef60683`<br>★ `e36a626cd85aa959`<br>★ `e556be5d75f48750` |
| `eb84be089be1d2ad` | DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 | `DOW-UAP-D187-DIA_Talking_Paper_for_Senator_Reid_Engagement_January-2009.pdf` | ★★★★ `2336391652e464e7`<br>★ `01462c0ae7ae11fa`<br>★ `09794af6a3bc6a5e`<br>★ `0a239f61280c04b7`<br>★ `1b12388706b102b2`<br>★ `1ea4aa21421ae21a`<br>★ `1fba74109e14a796`<br>★ `2614d548abf00afe`<br>★ `283d3e74494d62e9`<br>★ `31142d2382afe7fa`<br>★ `3c1bea102bcf6d3d`<br>★ `3ce8be2bc5df32c5`<br>★ `489b0d2796e42492`<br>★ `4957cfac5bb36849`<br>★ `4d1e6bb9817933e2`<br>★ `4fad3f3e2c1c02b1`<br>★ `53b2c13d968c20a7`<br>★ `560ed76e934fc3cf`<br>★ `59ff75534541ceba`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `67f4064924d9b2ea`<br>★ `709cb75831b06b8d`<br>★ `77b85bb717991d6c`<br>★ `7a3e7b2ddf6ec315`<br>★ `7e9e515272a733b6`<br>★ `83c3cc1c467859ce`<br>★ `8dea6e96b1264f65`<br>★ `933cbe3adb3f05f2`<br>★ `956c075b40eba1d2`<br>★ `9c4d434f127e470b`<br>★ `a63d1432f3acfa26`<br>★ `a9c334944a446503`<br>★ `a9ff06eb31aa121d`<br>★ `ab63d4985044151b`<br>★ `bd97e5a0db2a2060`<br>★ `c1bd264ba5e53aa7`<br>★ `ca4f8944ee3d4d22`<br>★ `ccf0dc3288839eed`<br>★ `cdf2768e98015cd8`<br>★ `dbe93a98aef60683`<br>★ `e36a626cd85aa959`<br>★ `e556be5d75f48750` |
| `f2ddd70dd412e9a6` | DOW-UAP-D209, Unresolved UAP Report, California, 1955 | `DOW-UAP-D209_Unresolved_UAP_Report_California-1955.pdf` | ★★★★ `85ff4af4c370705d`<br>★★ `49db6ad32f03b3d2`<br>★★ `7786bc783b363997`<br>★★ `9857104c43a78005`<br>★★ `b070c32d59e29aea`<br>★★ `bcd18465476c6e16`<br>★★ `eec55b38d442a47b`<br>★★ `f1ce486d2d219ba9`<br>★ `5b981a6a76d7aee2`<br>★ `875793f99e80eef5` |
| `f4ab0c81beca7768` | DOW-UAP-D197, Air Intelligence Information Report, Michigan, 1957 | `DOW-UAP-D197-Air_Intelligence_Information_Report_Michigan-1957.pdf` | ★★★★ `83b3d09a7f57df2c`<br>★★ `2bf3cd0066c4d9f1`<br>★ `150bb8c9ec2ec4ef`<br>★ `37c98c6519fe820e`<br>★ `8dbfa2ff9b54cd49`<br>★ `f834e90fde691f96` |
| `fa93265239231a44` | CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers | `CIA-UAP-D028-Assessment_of_National_Security_Issues_Relating_to_Flying_Saucers-1` | ★★★★ `a9ff06eb31aa121d`<br>★ `01462c0ae7ae11fa`<br>★ `09794af6a3bc6a5e`<br>★ `0a239f61280c04b7`<br>★ `1b12388706b102b2`<br>★ `1ea4aa21421ae21a`<br>★ `1fba74109e14a796`<br>★ `2336391652e464e7`<br>★ `2614d548abf00afe`<br>★ `283d3e74494d62e9`<br>★ `31142d2382afe7fa`<br>★ `3c1bea102bcf6d3d`<br>★ `3ce8be2bc5df32c5`<br>★ `489b0d2796e42492`<br>★ `4957cfac5bb36849`<br>★ `4d1e6bb9817933e2`<br>★ `4fad3f3e2c1c02b1`<br>★ `53b2c13d968c20a7`<br>★ `560ed76e934fc3cf`<br>★ `59ff75534541ceba`<br>★ `663b1884e0978845`<br>★ `6725cb67436e0bcc`<br>★ `67f4064924d9b2ea`<br>★ `709cb75831b06b8d`<br>★ `77b85bb717991d6c`<br>★ `7a3e7b2ddf6ec315`<br>★ `7e9e515272a733b6`<br>★ `83c3cc1c467859ce`<br>★ `8dea6e96b1264f65`<br>★ `933cbe3adb3f05f2`<br>★ `956c075b40eba1d2`<br>★ `9c4d434f127e470b`<br>★ `a63d1432f3acfa26`<br>★ `a9c334944a446503`<br>★ `ab63d4985044151b`<br>★ `bd97e5a0db2a2060`<br>★ `c1bd264ba5e53aa7`<br>★ `ca4f8944ee3d4d22`<br>★ `ccf0dc3288839eed`<br>★ `cdf2768e98015cd8`<br>★ `dbe93a98aef60683`<br>★ `e36a626cd85aa959`<br>★ `e556be5d75f48750` |

## Field-only changes (same card_id, different metadata)

_None._

## Row-level changes (same card_id, a row added or withdrawn)

_None._

## Date unresolved (2-digit year; stored value kept, else card field empty — MANUAL REVIEW)

| card_id | title | field | upstream value | reason |
|---|---|---|---|---|
| `f1dbd4b57a662790` | DOW-UAP-D276, Smoke Object AARO Memorandum for Record, 2026 | incident_date | `7/18/05` | no_century_evidence |
| `632436ec6e59e1b6` | DOW-UAP-D165, Unresolved Radar Detection, North America, 2023 | incident_date | `7/15/05` | no_century_evidence |
| `2614d548abf00afe` | DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 | incident_date | `12/10/26` | no_century_evidence |
| `ee59dc931c3c5a32` | DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 | incident_date | `5/10/05` | no_century_evidence |

## Date unresolved, still open (carried from an earlier tranche — MANUAL REVIEW)

| card_id | title | field | upstream value | reason | first flagged in |
|---|---|---|---|---|---|
| `04a82a0332cfe988` | DOW-UAP-PR166, Unresolved UAP Report, Middle East, 2020 | incident_date | `7/12/05` | no_century_evidence | `bae7455d6b5d` |
| `6c65ac68d3cf00f3` | DOW-UAP-PR168, Unresolved UAP Report, Middle East, 2026 | incident_date | `7/18/05` | no_century_evidence | `bae7455d6b5d` |
| `c178dd1cd7415f1c` | DOW-UAP-PR169, Unresolved UAP Report, Middle East, 2023 | incident_date | `7/15/05` | no_century_evidence | `bae7455d6b5d` |

_While a date is open the card keeps its stored 4-digit value, or is empty when there is none. To resolve one, add an entry to `data/date_resolutions.json` (`{"entries": [...]}`), one per card_id and field: `{"card_id": "<card_id>", "field": "<field>", "value": "M/D/YYYY", "curator": "<who>", "approved_at": "<ISO-8601 UTC>"}`. The value's month, day and last two year digits must match the upstream value, or the row stays unresolved (`manual_mismatch`). To record that a date stays unknown instead, add `{"card_id": "<card_id>", "field": "<field>", "value": null, "status": "acknowledged-unknown", "reason": "<why>", "curator": "<who>", "approved_at": "<ISO-8601 UTC>", "upstream_value": "M/D/YY"}`: the field stays as it is and the row stops forcing review while upstream's value is unchanged._

```json
    {"card_id": "f1dbd4b57a662790", "field": "incident_date", "value": "7/18/YYYY", "curator": "<who>", "approved_at": "<ISO-8601 UTC>"},
    {"card_id": "f1dbd4b57a662790", "field": "incident_date", "value": null, "status": "acknowledged-unknown", "reason": "<why it stays unknown>", "curator": "<who>", "approved_at": "<ISO-8601 UTC>", "upstream_value": "7/18/05"},
    {"card_id": "632436ec6e59e1b6", "field": "incident_date", "value": "7/15/YYYY", "curator": "<who>", "approved_at": "<ISO-8601 UTC>"},
    {"card_id": "632436ec6e59e1b6", "field": "incident_date", "value": null, "status": "acknowledged-unknown", "reason": "<why it stays unknown>", "curator": "<who>", "approved_at": "<ISO-8601 UTC>", "upstream_value": "7/15/05"},
    {"card_id": "2614d548abf00afe", "field": "incident_date", "value": "12/10/YYYY", "curator": "<who>", "approved_at": "<ISO-8601 UTC>"},
    {"card_id": "2614d548abf00afe", "field": "incident_date", "value": null, "status": "acknowledged-unknown", "reason": "<why it stays unknown>", "curator": "<who>", "approved_at": "<ISO-8601 UTC>", "upstream_value": "12/10/26"},
    {"card_id": "ee59dc931c3c5a32", "field": "incident_date", "value": "5/10/YYYY", "curator": "<who>", "approved_at": "<ISO-8601 UTC>"},
    {"card_id": "ee59dc931c3c5a32", "field": "incident_date", "value": null, "status": "acknowledged-unknown", "reason": "<why it stays unknown>", "curator": "<who>", "approved_at": "<ISO-8601 UTC>", "upstream_value": "5/10/05"},
    {"card_id": "04a82a0332cfe988", "field": "incident_date", "value": "7/12/YYYY", "curator": "<who>", "approved_at": "<ISO-8601 UTC>"},
    {"card_id": "04a82a0332cfe988", "field": "incident_date", "value": null, "status": "acknowledged-unknown", "reason": "<why it stays unknown>", "curator": "<who>", "approved_at": "<ISO-8601 UTC>", "upstream_value": "7/12/05"},
    {"card_id": "6c65ac68d3cf00f3", "field": "incident_date", "value": "7/18/YYYY", "curator": "<who>", "approved_at": "<ISO-8601 UTC>"},
    {"card_id": "6c65ac68d3cf00f3", "field": "incident_date", "value": null, "status": "acknowledged-unknown", "reason": "<why it stays unknown>", "curator": "<who>", "approved_at": "<ISO-8601 UTC>", "upstream_value": "7/18/05"},
    {"card_id": "c178dd1cd7415f1c", "field": "incident_date", "value": "7/15/YYYY", "curator": "<who>", "approved_at": "<ISO-8601 UTC>"},
    {"card_id": "c178dd1cd7415f1c", "field": "incident_date", "value": null, "status": "acknowledged-unknown", "reason": "<why it stays unknown>", "curator": "<who>", "approved_at": "<ISO-8601 UTC>", "upstream_value": "7/15/05"}
```

## Release window (2026-2026)

_lower: earliest 4-digit release_date year in the prior manifest; upper: year of the new manifest's fetched_at._

| card_id | title | upstream value | restored | evidence |
|---|---|---|---|---|
| `663b1884e0978845` | DOW-UAP-D215, Air Intelligence Information Report, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `3beb47c1e8fe2766` | DOW-UAP-D218, Air Intelligence Information Report, Maryland, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `b8368ff5e55cdaf0` | DOW-UAP-D226, Air Intelligence Information Report, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `ddbbdc2e3f5a747b` | DOW-UAP-D233, Excerpt from USAF UFO Report, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `da64aec515cd1af5` | DOW-UAP-D245, Flying Object Report, Maryland, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `6a56d9ca33e0d86e` | DOW-UAP-D250, Project Blue Book Case File, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `1cbb3faf45fde18c` | DOW-UAP-D251, Project Blue Book Case File, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `a9c334944a446503` | DOW-UAP-D258, Project Blue Book Case File, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `67f4064924d9b2ea` | DOW-UAP-D261, Project Blue Book Case File, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `f1dbd4b57a662790` | DOW-UAP-D276, Smoke Object AARO Memorandum for Record, 2026 | `12/11/26` | `12/11/2026` | release-window |
| `9c4d434f127e470b` | DOW-UAP-PR171, General Samford Press Conference, Part 1, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `7a3e7b2ddf6ec315` | DOW-UAP-PR172, General Samford Press Conference, Part 2, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `ccf0dc3288839eed` | DOW-UAP-PR173, General Samford Press Conference, Part 3, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `59ff75534541ceba` | CIA-UAP-D024, Approval in Principle, Research Concerned with UFOs, 1952 | `11/20/26` | `11/20/2026` | release-window |
| `1fba74109e14a796` | CIA-UAP-D025, Proposal to Consider Psychological Warfare Implications of UFO-Related Issues, 1952 | `11/20/26` | `11/20/2026` | release-window |
| `c1bd264ba5e53aa7` | CIA-UAP-D026, Summary Assessment of “Flying Saucers,” 1952 | `11/20/26` | `11/20/2026` | release-window |
| `283d3e74494d62e9` | CIA-UAP-D027, Office of Scientific Intelligence Briefing on “Flying Saucers,” 1952 | `11/20/26` | `11/20/2026` | release-window |
| `a9ff06eb31aa121d` | CIA-UAP-D028, Assessment of National Security Issues Relating to “Flying Saucers,” 1952 | `11/20/26` | `11/20/2026` | release-window |
| `7e9e515272a733b6` | CIA-UAP-D029, Official Diary Entry on “Flying Saucers,” 1952 | `11/20/26` | `11/20/2026` | release-window |
| `632436ec6e59e1b6` | DOW-UAP-D165, Unresolved Radar Detection, North America, 2023 | `11/20/26` | `11/20/2026` | release-window |
| `7e250f980dbe04bd` | DOW-UAP-D172, BAASS Ten-Month Report, July 2009 | `11/20/26` | `11/20/2026` | release-window |
| `1ea4aa21421ae21a` | DOW-UAP-D182, AAWSAP Statement of Work, August 2008 | `11/20/26` | `11/20/2026` | release-window |
| `53b2c13d968c20a7` | DOW-UAP-D183-Correspondence from Senator Harry Reid, June 2009 | `11/20/26` | `11/20/2026` | release-window |
| `933cbe3adb3f05f2` | DOW-UAP-D184, AAWSAP Talking Paper for Senator Reid Engagement, May 2009 | `11/20/26` | `11/20/2026` | release-window |
| `560ed76e934fc3cf` | DOW-UAP-D185, Review of AAWSAP Special Access Program Request, November 2009 | `11/20/26` | `11/20/2026` | release-window |
| `2614d548abf00afe` | DOW-UAP-D186, DIA Information Memorandum on AATIP (AAWSAP), December 2010 | `11/20/26` | `11/20/2026` | release-window |
| `2336391652e464e7` | DOW-UAP-D187, DIA Talking Paper for Senator Reid Engagement, January 2009 | `11/20/26` | `11/20/2026` | release-window |
| `489b0d2796e42492` | DOW-UAP-D188, Review of AAWSAP Contract Deliverables October 2009 | `11/20/26` | `11/20/2026` | release-window |
| `2bf3cd0066c4d9f1` | DOW-UAP-D189, Air Intelligence Information Report, Virginia, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `9e3f07c8857646ee` | DOW-UAP-D190, Air Intelligence Information Report, Massachusetts, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `37c98c6519fe820e` | DOW-UAP-D191, Air Intelligence Information Report, Texas, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `86d7a1d863e0aa9c` | DOW-UAP-D192, Air Intelligence Information Report, Nebraska, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `824e82661efd9be6` | DOW-UAP-D193, Air Intelligence Information Report, New Mexico, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `74ba46dddb1c0635` | DOW-UAP-D194, Air Intelligence Information Report, New Mexico, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `1a6803789389d94c` | DOW-UAP-D195, Air Intelligence Information Report, New Mexico, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `8dbfa2ff9b54cd49` | DOW-UAP-D196, Air Intelligence Information Report, Washington, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `83b3d09a7f57df2c` | DOW-UAP-D197, Air Intelligence Information Report, Michigan, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `150bb8c9ec2ec4ef` | DOW-UAP-D198, Air Intelligence Information Report, Japan, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `f834e90fde691f96` | DOW-UAP-D199, Air Intelligence Information Report, Iran, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `5237441ce69474c3` | DOW-UAP-D200, Air Intelligence Information Report, Peru, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `ee59dc931c3c5a32` | DOW-UAP-D201, Air Intelligence Information Report, Iran, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `5ded41ba35cfb81a` | DOW-UAP-D202, Air Intelligence Information Report, Peru, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `3b15eee7e4ab2adf` | DOW-UAP-D203, Air Intelligence Information Report, California, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `5644ea176ffa7d3f` | DOW-UAP-D204, Air Intelligence Information Report, Virginia, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `2bec7c552fdf002a` | DOW-UAP-D205, Air Intelligence Information Report, Japan, 1956 | `11/20/26` | `11/20/2026` | release-window |
| `eec55b38d442a47b` | DOW-UAP-D206, Unresolved UAP Report, California, 1953 | `11/20/26` | `11/20/2026` | release-window |
| `bcd18465476c6e16` | DOW-UAP-D207, Unresolved UAP Report, California, 1956 | `11/20/26` | `11/20/2026` | release-window |
| `49db6ad32f03b3d2` | DOW-UAP-D208, Unresolved UAP Report, California, 1965 | `11/20/26` | `11/20/2026` | release-window |
| `85ff4af4c370705d` | DOW-UAP-D209, Unresolved UAP Report, California, 1955 | `11/20/26` | `11/20/2026` | release-window |
| `7786bc783b363997` | DOW-UAP-D210, Unresolved UAP Report, California, 1957 | `11/20/26` | `11/20/2026` | release-window |
| `9857104c43a78005` | DOW-UAP-D211, Unresolved UAP Report, California, 1956 | `11/20/26` | `11/20/2026` | release-window |
| `f1ce486d2d219ba9` | DOW-UAP-D212, Unresolved UAP Report, California, 1966 | `11/20/26` | `11/20/2026` | release-window |
| `b070c32d59e29aea` | DOW-UAP-D213, Unresolved UAP Report, California, 1949 | `11/20/26` | `11/20/2026` | release-window |
| `ca4f8944ee3d4d22` | DOW-UAP-D214, U.S. Air Force Flying Discs File, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `8dea6e96b1264f65` | DOW-UAP-D216, Air Intelligence Information Report, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `218d3c1b9029790f` | DOW-UAP-D217, Air Intelligence Information Report, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `8292e7eef49ec47c` | DOW-UAP-D219, Air Intelligence Information Report, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `f10bcb3062d81418` | DOW-UAP-D220, Air Intelligence Information Report, Maryland, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `3744fffef738d748` | DOW-UAP-D221, Air Intelligence Information Report, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `d475abc8d21599f4` | DOW-UAP-D222, Air Intelligence Information Report, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `6725cb67436e0bcc` | DOW-UAP-D223, Air Intelligence Information Report, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `f4ad2f4ce18e781e` | DOW-UAP-D224, Air Intelligence Information Report, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `1b12388706b102b2` | DOW-UAP-D225, Air Intelligence Information Report, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `118cdf31795e8688` | DOW-UAP-D227, Air Intelligence Information Report, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `46980e5cb2dd5ca8` | DOW-UAP-D228, Air Intelligence Information Report, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `dd23eb9e136ea38a` | DOW-UAP-D229, Flying Object Report, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `3c1bea102bcf6d3d` | DOW-UAP-D230, Flying Object Report, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `01462c0ae7ae11fa` | DOW-UAP-D231, Flying Object Report, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `a63d1432f3acfa26` | DOW-UAP-D232, Flying Object Report, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `709cb75831b06b8d` | DOW-UAP-D234, Flying Object Report, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `6b849de67514db5c` | DOW-UAP-D235, Flying Object Report, Virginia and West Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `19f8d58d2610e47d` | DOW-UAP-D236, Flying Object Report, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `e556be5d75f48750` | DOW-UAP-D237, Flying Object Report, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `5fd95e8be1a4dc9e` | DOW-UAP-D238, Flash CIRVIS Evaluation, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `3ce8be2bc5df32c5` | DOW-UAP-D239, Flying Object Report, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `b8349ba44ef30aff` | DOW-UAP-D240, Flying Object Report, Maryland, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `6801203404932d10` | DOW-UAP-D241, Flying Object Report, Maryland, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `bb81ab5c42366f38` | DOW-UAP-D242, Flying Object Report, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `a08f8ff7dabf1c94` | DOW-UAP-D243, Flying Object Report, Maryland, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `d1bb6ae2504a2106` | DOW-UAP-D244, Flying Object Report, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `e36a626cd85aa959` | DOW-UAP-D246, Flying Object Report, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `9058a0beb511042d` | DOW-UAP-D247, Project Blue Book Case File, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `80a9cebcdb90ed02` | DOW-UAP-D248, Project Blue Book Case File, Maryland, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `6cc5027c781c0bd3` | DOW-UAP-D249, Project Blue Book Case File, Maryland, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `956c075b40eba1d2` | DOW-UAP-D252, Project Blue Book Case File, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `7346d5c7d994da94` | DOW-UAP-D253, Project Blue Book Case File, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `d673fa444f67c79f` | DOW-UAP-D254, Project Blue Book Case File, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `dbe93a98aef60683` | DOW-UAP-D255, Project Blue Book Case File, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `4d1e6bb9817933e2` | DOW-UAP-D256, Project Blue Book Case File, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `ab63d4985044151b` | DOW-UAP-D257, Project Blue Book Case File, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `4fad3f3e2c1c02b1` | DOW-UAP-D259, Project Blue Book Case File, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `09794af6a3bc6a5e` | DOW-UAP-D260, Project Blue Book Case File, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `35dd9f7cf7d7cb3f` | DOW-UAP-D262, Project Blue Book Case File, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `261728141373c200` | DOW-UAP-D263, Project Blue Book Case File, Virginia, 1952 | `12/11/26` | `12/11/2026` | release-window |
| `77b85bb717991d6c` | DOW-UAP-D264, Project Blue Book Case File, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `83c3cc1c467859ce` | DOW-UAP-D265, Project Blue Book July 1952 File, Folder 1, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `cdf2768e98015cd8` | DOW-UAP-D266, Project Blue Book July 1952 File, Folder 2, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `bd97e5a0db2a2060` | DOW-UAP-D267, General Samford Press Conference Transcript, Washington, D.C., 1952 | `12/11/26` | `12/11/2026` | release-window |
| `ccaf880f1cf8f2ac` | DOW-UAP-D268, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2013 | `12/11/26` | `12/11/2026` | release-window |
| `aa13bb669fd4f409` | DOW-UAP-D269, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2013 | `12/11/26` | `12/11/2026` | release-window |
| `32d89510251cd07b` | DOW-UAP-D270, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2014 | `12/11/26` | `12/11/2026` | release-window |
| `ff27abe1f6b61ccd` | DOW-UAP-D271, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2013 | `12/11/26` | `12/11/2026` | release-window |
| `89e06625882a2038` | DOW-UAP-D272, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2014 | `12/11/26` | `12/11/2026` | release-window |
| `8771b0cad094e949` | DOW-UAP-D273, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2014 | `12/11/26` | `12/11/2026` | release-window |
| `25edd8c1a04e5089` | DOW-UAP-D274, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2019 | `12/11/26` | `12/11/2026` | release-window |
| `433ebf23b076025b` | DOW-UAP-D275, U.S. Navy Aviation Hazard Report, Atlantic Ocean, 2014 | `12/11/26` | `12/11/2026` | release-window |
| `0a239f61280c04b7` | DOW-UAP-D277- Flying_Saucers_March_1948_to_July_1952 | `12/11/26` | `12/11/2026` | release-window |
| `060b245344506d49` | FAA-UAP-D001, SkyWatch Incident Report, Atlantic Ocean, 2015 | `12/11/26` | `12/11/2026` | release-window |
| `39f083913ba64281` | FAA-UAP-D002, SkyWatch Incident Report, Atlantic Ocean, 2016 | `12/11/26` | `12/11/2026` | release-window |
| `8f85962ca364f8f9` | FAA-UAP-D003, SkyWatch Incident Report, Atlantic Ocean, 2016 | `12/11/26` | `12/11/2026` | release-window |
| `106aef8619d09fe5` | FAA-UAP-D004, SkyWatch Incident Report, Atlantic Ocean, 2016 | `12/11/26` | `12/11/2026` | release-window |
| `518d4e90e55d57ed` | FAA-UAP-D005, SkyWatch Incident Report, Atlantic Ocean, 2020 | `12/11/26` | `12/11/2026` | release-window |
| `099642ffe944f07a` | FAA-UAP-D006, SkyWatch Incident Report, Washington, 2022 | `12/11/26` | `12/11/2026` | release-window |
| `6629630e75c13a36` | FAA-UAP-D007, SkyWatch Incident Report, Virginia, 2023 | `12/11/26` | `12/11/2026` | release-window |
| `aa91f604cfbf2961` | FAA-UAP-D008, SkyWatch Incident Report, Vermont, 2023 | `12/11/26` | `12/11/2026` | release-window |
| `e8a12fa8fe76164d` | FAA-UAP-D009, SkyWatch Incident Report, Arizona, 2023 | `12/11/26` | `12/11/2026` | release-window |
| `875793f99e80eef5` | FAA-UAP-D010, SkyWatch Incident Report, California, 2023 | `12/11/26` | `12/11/2026` | release-window |
| `b387970a6993323c` | FAA-UAP-D011, SkyWatch Incident Report, Florida, 2024 | `12/11/26` | `12/11/2026` | release-window |
| `5b981a6a76d7aee2` | FAA-UAP-D012, SkyWatch Incident Report, California, 2024 | `12/11/26` | `12/11/2026` | release-window |
| `31142d2382afe7fa` | NARA-UAP-D001, Informal Correspondence Concerning UFO Recovery, George W. Bush Presidential Library, 2006 | `12/11/26` | `12/11/2026` | release-window |
| `4957cfac5bb36849` | NARA-UAP-D002, George W. Bush Presidential Library, Informal Correspondence Concerning a Flying Disk Observation, 2004 | `12/11/26` | `12/11/2026` | release-window |
