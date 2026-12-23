# AIO Panel 18.2.5 Stable

[Wydanie 18.2.5 · 23.12.2026](https://aio-iptv-projekt.pages.dev/plugin-aio-panel) · [Archiwum dokumentacji](docs/archive/README.md)

**AIO Napisy PL** w tym wydaniu Panelu instaluje wersję 1.0.0. Do tłumaczenia bez Groq wybierz [AIO Napisy PL 2.0.0](https://aio-iptv-projekt.pages.dev/plugin-aio-napisy-pl) i uruchom AIO Local na komputerze.

Centrum narzędzi AIO Team dla odbiorników **Enigma2**. Autor: **Paweł Pawełek**. Interfejs po polsku i angielsku.

## Co się zmieniło w 18.2.5

EPG Import w sekcji EPG / Picony korzysta z repozytorium odbiornika. Na OpenPLi 10 Panel dołącza dostępny pakiet źródeł XMLTV i prawidłowo rozpoznaje status instalacji OPKG. Po instalacji uruchom ponownie GUI i wybierz źródła w EPGImport. Instalacja przez Panel nie wymusza restartu ani usuwania poprzedniej konfiguracji.

Wybór skórki jest ręczny. Wersja 5.1.0-r0 wymaga testów na odbiorniku. Obie wersje mają przypisane sumy SHA-256. AIO Napisy PL wymaga Pythona 3.

## Funkcje poprzedniego wydania

- **Czołówka startowa.** Pełnoekranowe intro pokazuje postęp sprawdzania list. Menu przygotowuje się pod czołówką i przejmuje ekran bez powrotu do obrazu TV po drodze. **OK** pomija czołówkę, **EXIT** zamyka. Czołówkę można wyłączyć w **AIO / Aktualizacje**.
- **Listy kanałów.** Najnowsze wydania są sprawdzane najpierw i wyświetlane według daty z katalogu, a nie nazwy ZIP. Każda lista pojawia się po weryfikacji. Uszkodzone i niezweryfikowane archiwa nie są wyświetlane. Przy wolnym źródle Panel po maksymalnie 8 sekundach przechodzi do menu i kontynuuje sprawdzanie w tle.
- **INFO przy listach.** Pełna nazwa, data wydania i autor, jeśli widnieje w katalogu. Dla AIO Team także krótki opis zmian z wybranego wydania, jeśli jest dostępny.
- **Softcam / OSCam.** Dodano OSCam Master Zeroconf z feedu tunera. Przy nim oraz przy NCam Panel pokazuje numer wydania dostępnego w danym systemie, zamiast ogólnej etykiety „najnowszy”.
- **Moje projekty.** INFO pokazuje status, dostępne wydanie i zgodność NeoRadio, PiconUpdatera oraz E2 Doctor.
- **Raport po nieudanej instalacji.** Można go przejrzeć i zapisać lokalnie. Panel nie wysyła raportu automatycznie.
- **Powrót do poprzedniego Stable.** Z menu można ręcznie przywrócić 18.2.4. Powrót zmienia tylko pakiet AIO Panel.

To wydanie dotyczy standardowego AIO Panel. Nie zmienia wariantu HD Satelit ani zawartości list AIO Team.

## Instalacja i aktualizacja

Z pilota wybierz **AIO / Aktualizacje → Kanał aktualizacji → Stable**, potem **Aktualizacja Wtyczki**. Po instalacji uruchom ponownie GUI. Dotyczy to także przejścia z kanału Test/Beta.

Do ręcznej instalacji wybierz pakiet odpowiedni dla systemu tunera:

- [IPK (OPKG)](release/enigma2-plugin-extensions-panelaio_18.2.5_all.ipk)
- [DEB (DPKG)](release/enigma2-plugin-extensions-panelaio_18.2.5_all.deb)

Powrót: **AIO / Aktualizacje → Powrót do Stable 18.2.4**, potwierdź i po zakończeniu uruchom ponownie GUI.

[Zmiany 18.2.5](changelog.txt) · [Historia wydań](docs/changelog-history.txt) · [Sumy SHA-256](SHA256SUMS.txt) · [Pochodzenie zdjęć](assets/previews/gallery-credits.txt) · [Licencja ikon](assets/icons/LICENSE-Fluent.txt) · [Zgłoszenia](https://github.com/OliOli2013/PanelAIO-Plugin/issues)
