from bark import SAMPLE_RATE, generate_audio, preload_models
from IPython.display import Audio
from scipy.io.wavfile import write as write_wav

# download and load all models
preload_models()

# generate audio from text
text_prompt = """
    ♪ The Dwarves of Thrynn... They worship a pantheon of gods and goddesses... They call them The Forgers... ♪
"""
print("Audio generating from text prompt")
audio_array = generate_audio(text_prompt)

# save audio
write_wav("voice.wav", SAMPLE_RATE, audio_array)