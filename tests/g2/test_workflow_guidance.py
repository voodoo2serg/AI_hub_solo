from hub.workflow_guidance import guidance,VERSION


def test_native_campaign_contract_is_host_scoped_and_never_grants_send():
    assert guidance('signal',True)==''
    assert guidance('voronka',False)==''
    value=guidance('voronka',True)
    assert VERSION=='r3-host-campaign/1'
    assert 'campaign.prepare' in value and 'Never invent recipients' in value
    assert 'native permissions' in value and 'separate explicit action' in value
    assert 'object ID' in value and 'WI-TED and RAGA are optional' in value
