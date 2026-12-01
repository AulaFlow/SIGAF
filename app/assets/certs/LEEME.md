# Certificado de la CA de SIGAF (HTTPS de la API)

Antes de compilar la versión final (APK, Windows), copia aquí el `ca.crt` de la
computadora que va a correr el servidor en la demo, con el nombre
**`sigaf_ca.crt`**. Cómo sacarlo: `docs/https_api.md`.

- Es solo la parte pública de la CA (no es secreto), pero cambia si en esa
  computadora se borran los volúmenes de Docker (`docker compose down -v`).
  Por eso no se sube al repositorio (`.gitignore`).
- Sin este archivo la app compila igual, pero no confía en `https://...:8443`.
