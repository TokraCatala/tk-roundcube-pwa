# tk-roundcube-pwa — el teu Roundcube com una app, sense botiga d'aplicacions

[English](README.md)

> **⚠️ Versió de proves, no definitiva.** S'ha provat en un laboratori, en una còpia d'un servidor amb
> Ubuntu 26.04 i en un servidor de veritat; en mòbils de veritat, encara molt poc. Prova-la primer en una
> còpia del servidor. El disseny i les opcions encara poden canviar.

Un plugin de Roundcube per instal·lar el teu propi correu web a Android, iPhone i ordinadors com una
aplicació (una PWA): amb icona pròpia, a pantalla completa, i sense Play Store, App Store ni cap
navegador concret. El correu es queda al teu servidor; el mòbil no en guarda res.

![Programar un missatge des del mòbil](docs/send-later-phone.png)

## Què fa

- **S'instal·la**: icona, nom, pantalla completa i dreceres a «Redacta» i «Contactes».
- El **botó enrere** funciona com en una app: torna enrere dins del correu en lloc de tancar-lo.
- **Sense connexió** ensenya una pàgina pròpia. Al mòbil no s'hi desa cap missatge.
- **Enviament programat al mòbil**: si fas servir el plugin `si_send_later`, el seu botó, que el tema
  Elastic amaga en pantalles petites, surt a la barra de sota (la imatge de dalt). L'enviament el fa
  aquell plugin.
- **Opcionals, apagats d'entrada**: «Comparteix a» des d'altres apps, enllaços `mailto:` i entrar amb
  **contrasenya d'aparell**, com un programa de correu.

No envia notificacions.

## Què cal

Roundcube 1.6 o posterior, PHP 7.4 o posterior i **HTTPS**. Provat amb Roundcube 1.7.7, PHP 8.3 i
Chromium fent de mòbil, amb els temes Elastic i `si_outlook_fluent`, i amb PHP 8.5 i Ubuntu 26.04.

## Instal·lació

```sh
git clone https://github.com/TokraCatala/tk-roundcube-pwa
cd tk-roundcube-pwa
sudo ./install.sh --url https://correu.exemple.cat   # troba el Roundcube sol; si no, --path
sudo ./install.sh --status
sudo ./install.sh --remove
```

L'instal·lador posa `pwa_app` **el primer** de la llista de plugins, crea una clau pròpia per al teu
servidor, comprova que el Roundcube encara arrenca i, si no, ho deixa tot com estava.

`--url` només serveix per comprovar-ho des de fora. En una còpia del servidor on el nom encara apunta
al de veritat, no l'hi posis.

Al mòbil obre el correu web i tria «Instal·la l'aplicació» (Android) o Comparteix → «Afegeix a la
pantalla d'inici» (iPhone).

## Configuració

`plugins/pwa_app/config.inc.php` (cada opció s'explica a `config.inc.php.dist`).

| Opció | D'entrada | |
|---|---|---|
| `pwa_app_name`, `pwa_app_short_name` | nom del producte, «Webmail» | nom de l'app |
| `pwa_app_icons` | buit | carpeta amb les teves icones |
| `pwa_app_theme` | `'base'` | tema del servidor: icones i colors de l'app |
| `pwa_app_theme_choice` | `true` | cada usuari se'n pot triar un altre |
| `pwa_app_install_hint`, `pwa_app_back_button` | `true` | |
| `pwa_app_share`, `pwa_app_mailto` | `false` | compartir des d'altres apps, enllaços de correu |
| `pwa_app_device_login` | `false` | entrar amb contrasenya d'aparell |

## Temes visuals

Un tema són colors, estil i icones, sense codi. N'hi ha dos:

- **Com el webmail** (`base`): l'app es veu igual que el correu web.
- **Outlook Fluent (taronja)** (`fluent`): per al tema [si_outlook_fluent](https://github.com/siensis/siOutlook).
  L'avís d'instal·lació agafa el color d'accent que tinguis triat, clar o fosc; les icones són
  taronges. Al mòbil amaga el botó «Correu nou» del tema, que trepitja la capçalera d'un missatge
  obert: per escriure hi ha el botó rodó de la llista.

Cada usuari el tria a Configuració → Preferències → Interfície de l'usuari → Aplicació del mòbil. Per fer-ne un de nou:
[themes/README.md](plugins/pwa_app/themes/README.md) (en anglès).

## Entrar amb contrasenya d'aparell

Per a servidors on cada mòbil o programa de correu té la seva contrasenya (passwd-file del Dovecot),
diferent de la de la bústia, que només s'accepta des del correu web.

**Llegeix això abans**: activat, la contrasenya d'un aparell «app» obre una sessió del correu web des
de qualsevol lloc **sense el segon factor**, i l'app instal·lada es queda dins. Tracta-la com el mòbil:
si el perds, esborra aquell aparell al servidor.

El navegador d'una sessió d'aparell no té mai la galeta de sessió del Roundcube, només una que
entén el connector: sense el connector, la sessió no s'accepta. Treu-lo amb `install.sh --remove`, que
també tanca aquestes sessions (la tasca `login` del Roundcube no mira la seva galeta: si esborres els
fitxers a mà, esborra també les sessions). Les altres tasques, com un calendari, queden tancades si no
les poses a `pwa_app_device_tasks`.

Què no pot fer una sessió així: canviar el segon factor, les contrasenyes, els filtres, les identitats
ni els ajustos que protegeixen el compte. Els connectors `identity_switch`,
`managesieve`, `password` i `enigma` no hi funcionen. `identity_switch` demana una cosa més: a la llista
de connectors, `pwa_app` ha d'anar abans (`install.sh` ja l'hi posa), o l'entrada amb contrasenya
d'aparell queda apagada. Si no, `identity_switch` es podria desar la contrasenya d'un aparell com si
fos la de la bústia.

**Més d'una bústia a l'app.** A l'app instal·lada, on hi havia l'adreça (damunt de les carpetes, o a la barra de dalt segons el tema) hi ha
una llista: canviar de bústia, afegir-ne una o treure'n. Cada bústia entra amb la contrasenya del seu
propi aparell «app», i un canvi és tancar la sessió i entrar de nou a l'altra. Fins a 5 bústies, a la
mateixa galeta xifrada. Si s'esborra un aparell al servidor, només surt de l'app la seva bústia; «Surt»
les treu totes. No hi ha avís de correu nou de la bústia que no tens oberta.

Com funciona:

1. Els aparells es diuen `bústia_app@domini` o `bústia_app-alguna-cosa@domini`. Cap altre nom d'aparell pot entrar al correu web.
2. El servidor de correu els ha d'acceptar des d'**una adreça interna més** (`127.0.0.2`) que només fan
   servir aquestes sessions. Al passwd-file:

   ```
   anna_app-mobil@exemple.cat:{ESQUEMA}hash::::::user=anna@exemple.cat allow_nets=127.0.0.2/32,…
   ```

   Deixa `127.0.0.2` **fora** de les línies dels altres aparells i de la contrasenya de la bústia.
3. Posa `$config['pwa_app_device_login'] = true;`.
4. La bústia ha d'haver entrat almenys un cop al correu web: un aparell no crea mai cap compte.

El servidor de correu comprova la contrasenya d'aparell a cada petició: si esborres l'aparell, l'app
queda fora a l'instant (amb `auth_cache_size = 0`). Si l'app passa una estona tancada, la contrasenya
torna des d'una galeta del mòbil, xifrada amb una clau que només té el servidor (AES-256-GCM,
`HttpOnly`, `Secure`, `SameSite=Lax`, 30 dies des de l'últim cop). En sortir, la galeta s'esborra del mòbil, però una
còpia que algú n'hagués fet abans continua valent fins que caduqui o fins que **esborris l'aparell al
servidor**.

**[Pas a pas, amb Dovecot 2.4](docs/device-login.ca.md)**: totes les ordres, com comprovar-ho i com desfer-ho.

Provat amb Dovecot 2.3 i 2.4.2.

## Seguretat dels fitxers públics

El manifest, el service worker, la pàgina sense connexió i les icones responen abans d'entrar. No
posen galetes, no creen sessió, només admeten `GET` i `HEAD` i porten una política de contingut
estricta. Mira [SECURITY.md](SECURITY.md).

## Proves

En una màquina o contenidor de proves, mai en un servidor de veritat:

```sh
sudo tests/lab.sh /carpeta/amb/un/roundcube/complet
python3 tests/test_pwa.py http://localhost:8088 /tmp/shots
python3 tests/test_device.py
python3 tests/test_review.py /ruta/del/roundcube/del/laboratori
python3 tests/test_accounts.py http://localhost:8088 /ruta/del/roundcube/del/laboratori
python3 tests/test_reopen.py
```

Calen Dovecot 2.3, PHP amb SQLite i Playwright amb Chromium.

## Llicència

GPL-3.0-or-later.
