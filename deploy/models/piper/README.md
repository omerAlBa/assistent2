# Piper-Stimme

Piper braucht ein Stimmmodell (`.onnx`) und dessen Konfigurationsdatei (`.onnx.json`),
beide zusammen. Deutsche Stimmen liegen im Hugging-Face-Repository
`rhasspy/piper-voices` unter `de/de_DE/...`.

**Ungeprueft:** ohne Netzzugang geschrieben, Dateinamen und Stimmenauswahl im
Wartungsfenster gegenpruefen.

## Ablauf, im Wartungsfenster

```
./deploy/models/download.sh \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/thorsten/medium/de_DE-thorsten-medium.onnx \
  de_DE-thorsten-medium.onnx

./deploy/models/download.sh \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/thorsten/medium/de_DE-thorsten-medium.onnx.json \
  de_DE-thorsten-medium.onnx.json
```

Beide Dateien muessen im selben Verzeichnis liegen, `PiperVoice.load` erwartet die
`.json`-Datei neben der `.onnx`-Datei mit demselben Namen. `PIPER_STIMME_PFAD` in
`/etc/punkt/punkt.env` zeigt auf die `.onnx`-Datei.

Stimmenwahl ist Geschmackssache und nicht durch eine Regel vorgegeben; `thorsten` ist
eine der bekannteren freien deutschen Piper-Stimmen, andere aus demselben Repository
sind gleichwertig einsetzbar.
