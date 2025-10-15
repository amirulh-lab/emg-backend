import numpy as np

def process_emg_data(df):
    rms = np.sqrt(np.mean(df**2, axis=0))
    psd = np.mean(np.abs(np.fft.fft(df))**2, axis=0)
    features = np.concatenate([rms, psd])
    return features
