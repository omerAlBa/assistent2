# Whisper-Modell fuer den STT-Dienst

faster-whisper laedt kein Hugging-Face-Modell direkt, sondern ein CTranslate2-Format.
large-v3-turbo muss dafuer einmalig umgewandelt werden.

**Ungeprueft:** Dieser Ablauf wurde ohne Netzzugang aus der Dokumentation von
faster-whisper und ctranslate2 zusammengestellt und ist nicht gegen eine tatsaechliche
Umwandlung verifiziert. Im Wartungsfenster gegenpruefen, bevor er als verbindlich gilt.

## Ablauf, im Wartungsfenster

```
pip install ctranslate2 transformers[torch]

ct2-transformers-converter \
  --model openai/whisper-large-v3-turbo \
  --output_dir large-v3-turbo-ct2 \
  --quantization int8 \
  --copy_files tokenizer.json preprocessor_config.json
```

Das Ergebnisverzeichnis `large-v3-turbo-ct2` wird als Ganzes auf die VM uebertragen,
nicht als einzelne Datei wie bei llama.cpp. Fuer die Pruefsumme in
`deploy/models/HASHES` wird deshalb kein einzelner Dateihash gebildet, sondern ein
Hash ueber ein Tar-Archiv des Verzeichnisses:

```
tar -cf large-v3-turbo-ct2.tar large-v3-turbo-ct2/
sha256sum large-v3-turbo-ct2.tar
```

Diese Summe in `deploy/models/HASHES` eintragen, das Archiv nach `PUNKT_MODELLE_WHISPER`
entpacken und `WHISPER_MODELL` in `/etc/punkt/punkt.env` auf `large-v3-turbo-ct2`
setzen.

## Fallback

Schlaegt die Umwandlung von large-v3-turbo fehl oder ist sie zu langsam fuer die
CPU-Bandbreite aus HANDOFF.md Abschnitt 3, ist `medium` der dokumentierte Fallback,
siehe HANDOFF.md 12.2 (nicht distil-whisper, das ist englischsprachig). Gleicher
Ablauf mit `--model openai/whisper-medium`.
