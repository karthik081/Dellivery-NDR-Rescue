import sys
sys.path.insert(0,'backend')
from app.agent import detect_language, classify, mask_pii

def test_language_scripts():
    assert detect_language('வணக்கம்')=='ta'
    assert detect_language('नमस्ते')=='hi'
    assert detect_language('Bhai kal aana')=='hinglish'

def test_safety_intents():
    assert classify('STOP')=='opt_out'
    assert classify('I never ordered this')=='rto'

def test_mask_pii():
    masked=mask_pii('Call 9876543210, pin 560001')
    assert '9876543210' not in masked and '560001' not in masked
