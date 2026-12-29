# Quedar-se dins de l'app: posar-ho al servidor

[English](device-login.md)

El plugin sol ja et dona l'app: hi entres amb la contrasenya de sempre i el codi del mòbil. Això és per
al pas següent: que l'app **es quedi dins** i pugui tenir **més d'una bústia**. Per això cada mòbil
entra amb una contrasenya pròpia, la d'un aparell «app».

És per a Dovecot 2.4 i Postfix (Ubuntu 26.04, amb Virtualmin o sense). Serveix encara que ja tinguis
contrasenyes per aparell fetes d'una altra manera: les de l'app van en un fitxer a part i **no toquen
les que ja tens**.

> **Abans de començar.** Qui tingui la contrasenya d'un aparell «app» obre el correu web des de
> qualsevol lloc, sense el codi del mòbil. Fes una còpia del servidor o prova-ho primer en un de proves.

Totes les ordres són com a `root`. Canvia `anna@exemple.cat` per la teva bústia.

## 1. Mirar què tens (no canvia res)

```sh
dovecot --version; postconf -h mail_version; php -v | head -1
echo "--- com entra la gent al Dovecot"; doveconf -n | sed -n '/^passdb/,/^}/p'
echo "--- memoria cau: $(doveconf -h auth_cache_size)"
postconf smtpd_sasl_type
for p in 143 587; do timeout 5 bash -c "</dev/tcp/127.0.0.2/$p" 2>/dev/null && echo "127.0.0.2:$p respon" || echo "127.0.0.2:$p NO respon"; done
doveadm user anna@exemple.cat
```

| Què surt | Què vol dir |
|---|---|
| Dovecot 2.3 | Aquesta guia no et val: la configuració s'escriu d'una altra manera. |
| `smtpd_sasl_type = dovecot` | Bé. |
| `smtpd_sasl_type = cyrus` | Podràs llegir el correu a l'app, però **no enviar-ne**. Atura't aquí i resol-ho abans. |
| `127.0.0.2:143 NO respon` | El Dovecot només escolta en algunes adreces: mira `listen`. Si és el 587, mira `inet_interfaces` al Postfix. Si el teu Roundcube fa servir el 993 i el 465, prova aquells ports. |
| La memòria cau no és `0` | Després d'esborrar un aparell, cal `doveadm auth cache flush`. |
| `doveadm user` no troba la bústia | El teu Dovecot li diu d'una altra manera. Busca el nom bo: el necessites al pas 4. |

## 2. Posar el plugin

```sh
cd /root && git clone https://github.com/TokraCatala/tk-roundcube-pwa
cd tk-roundcube-pwa && ./install.sh
```

Si no troba el Roundcube, digues-li on és: `./install.sh --path /home/…/public_html`. Si alguna cosa no
va, ho deixa tot com estava.

Comprova ara que el correu web continua anant bé amb la contrasenya de sempre.

## 3. Dir al Dovecot que hi ha aparells «app»

```sh
install -m 640 -o root -g dovecot /dev/null /etc/dovecot/pwa-app
cat >/etc/dovecot/conf.d/01-pwa-app.conf <<'FI'
# Aparells de l'app del correu web (tk-roundcube-pwa): bústia_app@domini i bústia_app-nom@domini
passdb pwa-app {
  driver = passwd-file
  passwd_file_path = /etc/dovecot/pwa-app
  username_filter = *_app@* *_app-*@*
  result_failure = return-fail
  result_internalfail = return-fail
}
FI
doveconf -n >/dev/null && systemctl reload dovecot
doveconf -n | grep '^passdb'
```

**`passdb pwa-app` ha de sortir la primera** de la llista. Si no hi surt, és que n'hi ha una altra
abans al `dovecot.conf`: mou aquest bloc a sobre d'ella.

Si `doveconf` dona un error, esborra `/etc/dovecot/conf.d/01-pwa-app.conf` i torna a carregar el Dovecot.

## 4. Crear la contrasenya d'un mòbil

```sh
B=anna@exemple.cat                 # la bústia, tal com entra al correu web
N=${B%@*}_app@${B#*@}              # el nom de l'aparell: anna_app@exemple.cat
C=$(openssl rand -hex 10 | sed 's/..../&-/g; s/-$//')
H=$(openssl passwd -6 -stdin <<<"$C")
if grep -q "^$N:" /etc/dovecot/pwa-app; then echo "Ja hi ha $N: esborra'l abans"; else
  echo "$N:{SHA512-CRYPT}$H::::::user=$B allow_nets=127.0.0.2/32" >>/etc/dovecot/pwa-app
  echo "Usuari: $N"; echo "Contrasenya: $C"
fi
```

- Un aparell per a cada mòbil. Per al segon, canvia `_app@` per `_app-tauleta@`.
- `user=` és el nom que el Dovecot dona a la bústia (el de `doveadm user` del pas 1).
- `allow_nets=127.0.0.2/32` fa que aquesta contrasenya **només** valgui a l'app: ni en un programa de
  correu, ni enlloc més.
- La bústia no pot tenir cap `_` al nom.

**Comprova-ho** abans de continuar (cada ordre et demana la contrasenya):

```sh
doveadm auth test -x rip=127.0.0.2 "$N"      # ha de dir: auth succeeded
doveadm auth test -x rip=127.0.0.1 "$N"      # ha de dir: auth failed
doveadm auth test -x rip=203.0.113.10 "$N"   # ha de dir: auth failed
```

Si la segona o la tercera diu `auth succeeded`, no continuïs: hi ha una altra regla que accepta aquest
nom.

## 5. Engegar-ho

```sh
F=/home/…/public_html/plugins/pwa_app/config.inc.php     # dins de la carpeta del teu Roundcube
sed -i "s/^\(\$config\['pwa_app_device_login'\] = \)false;/\1true;/" "$F"
grep device_login "$F"                                   # ha d'acabar en: true;
systemctl reload 'php*-fpm'
```

Si tens Fail2Ban, que no bloquegi mai el mateix servidor: a `[DEFAULT]` de `/etc/fail2ban/jail.local`,
afegeix `127.0.0.0/8 ::1` a `ignoreip`, i després `systemctl reload fail2ban`. Si no, un mòbil amb la
contrasenya vella podria deixar tothom sense app.

## 6. Al mòbil

1. Si la bústia no ha entrat mai al correu web, entra-hi una vegada des de l'ordinador.
2. Obre el correu web al mòbil i instal·la'l: «Instal·la l'aplicació» (Android) o Comparteix →
   «Afegeix a la pantalla d'inici» (iPhone).
3. **Obre'l des de la icona** i entra amb l'usuari i la contrasenya de l'aparell (pas 4), no amb els de
   sempre.
4. Tanca'l del tot i torna'l a obrir: ha de continuar dins.

Per afegir una altra bústia, crea-li un aparell (pas 4). A l'app, toca la teva adreça, a dalt de les
carpetes, i tria «Afegeix un compte…».

## Si perds un mòbil

```sh
sed -i '/^anna_app@exemple\.cat:/d' /etc/dovecot/pwa-app
doveadm auth cache flush; doveadm kick anna@exemple.cat
```

Si a l'app hi havia més d'una bústia, esborra l'aparell de cadascuna.

## Si no va

| Què passa | Què cal mirar |
|---|---|
| Ha entrat i, en obrir-lo de nou, torna a demanar la contrasenya | Hi has entrat amb la contrasenya de sempre, no amb la de l'aparell, o des del navegador i no des de la icona. Cal la versió 0.3.1 o posterior. |
| No accepta l'aparell | El registre del Dovecot, i les tres comprovacions del pas 4. |
| Entra, però no envia | `smtpd_sasl_type` ha de ser `dovecot`. Si el Postfix només deixa enviar a cada usuari des de la seva adreça, el nom que hi arriba és el de `user=`. |
| Tens `identity_switch` | `pwa_app` ha d'anar abans a la llista de plugins (`install.sh` ja ho fa). Dins de l'app no funciona: es canvia de bústia des de l'adreça. |
| Tens un altre plugin de segon factor que no és `twofactor_gauthenticator` | Pot demanar el codi també a l'app o tancar la sessió. No s'ha provat. |

## Treure-ho tot

```sh
/root/tk-roundcube-pwa/install.sh --remove
rm -f /etc/dovecot/conf.d/01-pwa-app.conf /etc/dovecot/pwa-app
doveconf -n >/dev/null && systemctl reload dovecot
```
