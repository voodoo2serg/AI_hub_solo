"""Versioned host-tool contract; no native credentials, data fetch or model authority."""
VERSION='r3-host-campaign/1'
GUIDANCE='''
CRM: You may PROPOSE a campaign draft using exactly this JSON in a fenced json block:
{"tool":"campaign.prepare","title":"subject","text":"body with optional {name}","channel":"email"}
Channel may be email or telegram. Never invent recipients, IDs, roles, consents or links.
The host uses the employee's selected project/people and native permissions. If data is missing,
direct the employee to People, Materials or Connections. A proposal is not an executed action.
Only a native receipt with state prepared and an object ID proves the draft was saved.
Sending is a separate explicit action in the campaign. Do not claim sent from a proposal.
WI-TED and RAGA are optional and are not required for email or Telegram preparation.
'''


def guidance(host,production):
    return GUIDANCE if production and host=='voronka' else ''
