/*
 * Minimaler Service Worker, nur fuer die Installierbarkeit der PWA.
 *
 * Kein Zwischenspeichern von Antworten: der ganze Zweck der Anwendung ist
 * serverseitige Verarbeitung durch das Sprachmodell und die Transkription, ein
 * zwischengespeicherter Offline-Zustand waere irrefuehrend statt hilfreich.
 * Anfragen laufen deshalb unveraendert durch, siehe Regel 1 und Regel 3: auch
 * dieser Service Worker darf nichts ausserhalb der eigenen Herkunft anfragen.
 */

self.addEventListener("install", function (ereignis) {
  self.skipWaiting();
});

self.addEventListener("activate", function (ereignis) {
  ereignis.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", function (ereignis) {
  ereignis.respondWith(fetch(ereignis.request));
});
