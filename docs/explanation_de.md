# Einfach erklärt

**Autor:** Omid Abduli

## Was macht das Programm?

Stell dir vor, du schreibst jeden Tag auf, wie es einem See geht: Wie warm ist das Wasser? Wie stark ist der Wind? Wie viel Sauerstoff ist drin? Nach ein paar Jahren fragst du dich: **Was passiert mit dem Sauerstoff, wenn der nächste Sommer zwei Grad wärmer wird?**

Das Programm liest deine Aufzeichnungen, lernt daraus, wie die Dinge zusammenhängen, und rechnet deine Frage durch.

## 1. Aufräumen

In jeder Tabelle steckt etwas Unordnung. Manchmal steht dort `-999`, weil das Messgerät ausgefallen ist. Das Programm erkennt solche Zahlen und behandelt sie als fehlend. Sehr hohe oder tiefe Werte bleiben stehen, denn ein Sturm ist kein Fehler. Am Ende siehst du eine Liste mit allem, was aufgefallen ist.

## 2. Ein bisschen Gedächtnis

Ein See reagiert langsam. Deshalb schaut das Programm nicht nur auf heute, sondern auch auf den Durchschnitt der letzten Tage. Und es weiß, welche Jahreszeit gerade ist.

## 3. Ein Wettbewerb

Vier Kandidaten treten gegeneinander an:

- **Der Kalender** sagt nur, was um diese Jahreszeit normal ist.
- **Die Linie** rechnet geradeaus: ein Grad mehr, so viel Sauerstoff weniger.
- **Die Bäume** sind ein Team aus vielen kleinen Helfern. Jeder verbessert die Fehler der Helfer vor ihm.
- **Das Doppel** beginnt mit der Linie, und die Bäume verbessern den Rest.

Alle müssen vergangene Zeiten vorhersagen, die sie noch nicht gesehen haben. Der Beste gewinnt. Sind zwei fast gleich gut, gewinnt der einfachere. Beim Beispiel-See gewinnt die Linie.

## 4. Die Prüfung

Das letzte Stück deiner Daten bleibt bis zum Schluss versteckt. Erst dann muss der Sieger es vorhersagen. So sieht man ehrlich, wie gut er ist.

- **Typischer Fehler:** So weit liegt er im Durchschnitt daneben. Kleiner ist besser.
- **Besser als der Kalender:** Wer nur die Jahreszeit kennt, liegt beim See schon ziemlich richtig. Interessant ist, was darüber hinaus dazukommt.

## 5. Ein Bereich statt einer Zahl

Niemand kennt die Zukunft genau. Deshalb zeigt das Programm einen Bereich, in dem ungefähr 9 von 10 Werten liegen sollten. Wird es in deinem Szenario wärmer als jemals gemessen, sagt es dir das auch. Dort kann noch niemand nachprüfen, ob es stimmt.

## 6. Warum?

Zum Schluss zeigt das Programm, was den Sauerstoff nach oben oder unten geschoben hat: zum Beispiel zuerst das warme Wasser, dann die Algen, und der Regen fast gar nicht. Das ist noch kein Beweis für eine Ursache. Aber du kannst prüfen, ob das Ergebnis Sinn ergibt.
