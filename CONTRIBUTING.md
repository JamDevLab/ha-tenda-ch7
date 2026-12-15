# Contributing / Mitwirken

**English** · [Deutsch](#deutsch)

## English

Thanks for helping out! For larger changes, please open an issue first so we can agree on the idea.

### Development

- Requirements and test commands: see [Development](README.md#development).
- Keep it small: the `pytenda` library stays stdlib-only; please don't add libraries unless there is a strong reason.
- Run `python3 -m unittest discover -s tests -t .` (library) and the Home Assistant tests (`.venv-ha/bin/python -m pytest`) before opening a pull request. Core logic gets a test.
- A new control is only added after it was tested on a real camera: write a value, read it back, restore it.
- UI strings live in `custom_components/tenda_ch7/strings.json`.
- Never commit firmware, APKs, captures with serial numbers or tokens, or camera credentials.

### License of contributions

Contributions are accepted under the [Apache License 2.0](LICENSE), see section 5 ("Submission of Contributions"): unless you state otherwise, a contribution you submit is licensed under Apache-2.0 without further terms. You wrote it yourself or have the right to submit it. If you used AI tools, you reviewed the result and say so in the pull request.

## Deutsch

Danke, dass du mithelfen möchtest! Bitte öffne bei größeren Änderungen zuerst ein Issue, damit wir die Idee abstimmen können.

### Entwicklung

- Voraussetzungen und Testbefehle: siehe [Development](README.md#development).
- Klein halten: Die Bibliothek `pytenda` nutzt nur die Standardbibliothek; bitte keine Bibliotheken hinzufügen, außer es gibt einen guten Grund.
- Vor dem Pull Request `python3 -m unittest discover -s tests -t .` (Bibliothek) und die Home-Assistant-Tests (`.venv-ha/bin/python -m pytest`) ausführen. Kernlogik bekommt einen Test.
- Eine neue Steuerung kommt erst hinein, wenn sie an einer echten Kamera getestet wurde: Wert schreiben, zurücklesen, wiederherstellen.
- Oberflächentexte stehen in `custom_components/tenda_ch7/strings.json`.
- Niemals Firmware, APKs, Mitschnitte mit Seriennummern oder Tokens oder Kamera-Zugangsdaten einchecken.

### Lizenz der Beiträge

Beiträge werden unter der [Apache License 2.0](LICENSE) angenommen, siehe Abschnitt 5 („Submission of Contributions“): Sofern du nichts anderes angibst, steht ein eingereichter Beitrag ohne weitere Bedingungen unter Apache-2.0. Du hast ihn selbst geschrieben oder hast das Recht, ihn einzureichen. Wenn du KI-Werkzeuge genutzt hast, hast du das Ergebnis geprüft und kennzeichnest das im Pull Request.
