from app.fake_gemini import demo_handler, last_user_text
from app.gemini import pcm_to_wav, tone_pcm


def test_demo_handler_greets_and_verifies():
    verify = demo_handler({"messages": [{"role": "user", "content": "CUST-1001 last four 4412"}]})
    assert verify["tool_calls"][0]["name"] == "verify_caller"
    dana = demo_handler({"messages": [{"role": "user", "content": "Hi, this is Dana Reyes, customer ID C-1001."}]})
    assert "tool_calls" not in dana
    assert "4412" not in str(dana)
    assert "Alex" not in str(dana)


def test_wav_and_tone_have_bytes():
    pcm = tone_pcm(0.05)
    wav = pcm_to_wav(pcm, rate=24000)
    assert wav[:4] == b"RIFF"
    assert last_user_text({"messages": [{"role": "user", "content": "Hi"}]}) == "Hi"
