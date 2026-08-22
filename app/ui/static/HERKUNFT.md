# Herkunft statischer Dateien

Kein CDN, keine externe Einbindung. Regel 1 und Regel 3 gelten auch fuer den Browser:
die Seite darf nichts nachladen, was nicht von dieser VM kommt.

## htmx.min.js

Wird bewusst nicht im Repo mitgeliefert, sondern im Wartungsfenster geladen und dann
committet, zusammen mit der hier eingetragenen Summe. Bis dahin fehlt die Datei; die
Oberflaeche bleibt benutzbar, weil das Formular ein normales POST-Formular ist und der
Server ohne HX-Request-Kopf die vollstaendige Seite zurueckgibt.

Vorgehen im Wartungsfenster, siehe docs/netzwerk.md Abschnitt 4:

```
curl -fsSLo app/ui/static/htmx.min.js https://unpkg.com/htmx.org@<VERSION>/dist/htmx.min.js
sha256sum app/ui/static/htmx.min.js
```

Danach hier eintragen:

```
htmx.min.js   Version: ______   sha256: ______   geladen am: ______
```

Die Datei ist von `.gitignore` nicht ausgeschlossen und wird mitversioniert. Grund: die
VM soll nach dem Wartungsfenster nichts mehr nachladen muessen.
