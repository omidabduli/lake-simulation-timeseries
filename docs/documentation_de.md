# Technische Dokumentation

**Autor:** Omid Abduli

Diese Dokumentation beschreibt die Berechnungen in `forecast/`. Eine einfache Einführung steht in [explanation_de.md](explanation_de.md).

## 1. Aufgabe

Gegeben sind eine Messreihe $y_t$, mehrere Einflussgrößen $x_t$ für denselben Zeitraum und ein Szenario, in dem nur die Einflussgrößen bekannt sind. Gesucht ist $y_t$ für das Szenario, zusammen mit einem Bereich und einer Erklärung.

## 2. Daten einlesen (`data.py`)

- **Datum:** Bei Text wird die Reihenfolge von Tag und Monat aus der ganzen Spalte bestimmt. Punkte bedeuten Tag zuerst. Bleibt es mehrdeutig, wird Tag/Monat angenommen und gemeldet.
- **Zahlen als Text** werden umgewandelt, auch `1.234,5`.
- **Fehlwert-Codes** wie −999 gelten nur als fehlend, wenn sie mehr als fünf Interquartilsabstände vom Rest der Spalte entfernt liegen. Ein Luftdruck von 999 hPa bleibt deshalb erhalten.
- **Extreme Werte** (mehr als drei Interquartilsabstände) werden gemeldet, aber nur auf Wunsch entfernt.
- **Lücken in der Zielgröße** werden nie gefüllt. Diese Zeilen fehlen beim Lernen.

## 3. Eingangsgrößen (`features.py`)

Jede Einflussgröße geht direkt und als gleitendes Mittel über die letzten $w$ Zeilen ein (Voreinstellung $w = 3$ und $7$). Es werden nur vergangene Werte verwendet. Im Szenario wird das Mittel aus den letzten Messungen fortgesetzt, sofern dazwischen keine Lücke liegt.

Der Jahres- und der Tagesgang werden mit zwei Schwingungen beschrieben:

$$\sin\frac{2\pi k t}{P},\quad \cos\frac{2\pi k t}{P},\qquad k = 1, 2$$

Der Jahresgang wird ab etwa anderthalb Jahren Messdauer verwendet.

## 4. Modelle (`models.py`)

| Modell | Beschreibung |
|---|---|
| Saisonmittel | Mittel je Kalendertag, über 15 Tage geglättet. Es dient als Vergleich. |
| Linear | Ridge-Regression auf standardisierten Größen |
| Bäume | Gradient Boosting mit XGBoost |
| Linear + Bäume | Die Bäume lernen den Rest, den die lineare Regression übrig lässt. |

Die Ridge-Regression minimiert

$$\lVert y - Z\beta \rVert^2 + \lambda \lVert \beta \rVert^2$$

Mit der Singulärwertzerlegung $Z = U S V^\top$ gibt es dafür eine geschlossene Lösung. $\lambda$ wird durch verallgemeinerte Kreuzvalidierung bestimmt.

Entscheidungsbäume liefern außerhalb des gemessenen Bereichs einen konstanten Wert. Die lineare Regression setzt den Zusammenhang fort. Das ist bei Erwärmungsszenarien ein wichtiger Unterschied.

## 5. Auswahl und Prüfung (`pipeline.py`)

Die Messreihe wird in bis zu vier Fenster geteilt. Jedes ist so lang wie das Szenario, höchstens aber ein Fünftel der Daten.

1. Auf den ersten drei Fenstern treten alle Modelle an. Gelernt wird immer nur mit Daten, die vor dem Fenster liegen.
2. Es gewinnt der kleinste mittlere RMSE. Ein einfacheres Modell gewinnt, wenn es weniger als 2 % schlechter ist.
3. Das vierte, jüngste Fenster ist an der Auswahl nicht beteiligt. Nur daraus stammen die angezeigten Kennwerte.
4. Danach lernt der Sieger noch einmal mit allen Messungen.

$$\mathrm{RMSE} = \sqrt{\frac{1}{n}\sum (y_t - \hat y_t)^2}, \qquad \mathrm{Gewinn} = 1 - \frac{\mathrm{RMSE}_\text{Modell}}{\mathrm{RMSE}_\text{Saisonmittel}}$$

Der Gewinn gegenüber dem Saisonmittel ist aussagekräftiger als $R^2$. Bei stark saisonalen Größen erreicht schon der Kalender allein ein hohes $R^2$.

## 6. Vorhersagebereich

Die halbe Breite des Bereichs ist das Quantil der absoluten Fehler, die das Modell auf ungesehenen Daten gemacht hat (Split Conformal Prediction):

$$q = |e|_{(\lceil (n+1)\cdot 0{,}9 \rceil)}$$

Eine Normalverteilung wird nicht vorausgesetzt. Im letzten Fenster wird geprüft, wie viele Werte wirklich im Bereich liegen. Der Bereich enthält den Fehler des Modells, nicht die Unsicherheit des Szenarios.

## 7. Erklärung

Jede Vorhersage wird in eine Konstante und einen Beitrag je Eingangsgröße zerlegt. Beim linearen Modell ist der Beitrag $\beta_j z_j$, bei den Bäumen der exakte TreeSHAP-Wert. Die Beiträge der gleitenden Mittel zählen zur ursprünglichen Größe. Angezeigt wird der Unterschied zum Durchschnitt derselben Monate in der Messreihe.

Die Beiträge beschreiben das Modell. Sie beweisen keine Ursache. Größen, die sich immer gemeinsam ändern, teilen sich den Beitrag.

## 8. Ergebnis für das Beispiel

Das Beispiel ist künstlich erzeugt. Die Fehler sind RMSE in mg/L.

| Modell | Fehler auf den Auswahlfenstern |
|---|---|
| Linear | 0,176 |
| Linear + Bäume | 0,178 |
| Bäume | 0,191 |
| Saisonmittel | 0,250 |

Im letzten, bis dahin unbenutzten Jahr beträgt der Fehler 0,179 mg/L, das Saisonmittel liegt bei 0,238. Der 90-%-Bereich enthielt 90 % der Tage.
