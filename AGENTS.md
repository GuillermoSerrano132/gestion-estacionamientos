# AGENTS.md — Gestión de Estacionamientos

## Reglas permanentes

- Este es un proyecto académico de gestión de estacionamientos. El stack obligatorio es **Python, Streamlit y SQLite**. Mantén una arquitectura simple, comprensible y defendible académicamente: entrada y vistas Streamlit, servicios de negocio y persistencia SQLite.
- No migres a React, Next.js, FastAPI ni a otros frameworks independientes. Usa HTML, CSS y JavaScript únicamente como recursos auxiliares de presentación cuando sean necesarios; no traslades al navegador la lógica de negocio, autenticación ni permisos.
- Prioriza la configuración y los componentes nativos de Streamlit. Introduce dependencias solo cuando la alternativa nativa no cubra una necesidad comprobada y documenta su compatibilidad y coste. Evita sobreingeniería, duplicación y abstracciones sin reutilización concreta.
- Conserva las reglas de negocio, autenticación, autorización por rol y pertenencia, persistencia y funcionalidades existentes. Mantén ambas modalidades: particular (B2C) y por convenio empresarial (B2B). La visibilidad de un control no sustituye la autorización en servicios.
- Preserva la base y el trabajo local. No incorpores datos ficticios a una base existente; usa bases nuevas y separadas para demos o datos de prueba. No versiones SQLite, respaldos, credenciales ni secretos. No ejecutes reinicios de datos ni operaciones Git destructivas como parte de una validación.
- Usa español para la interfaz, etiquetas y mensajes. Antes de modificar cualquier interfaz, consulta [el sistema de diseño](docs/DESIGN_SYSTEM.md).
- Resuelve autónomamente decisiones técnicas menores. Agrupa cambios relacionados, ejecuta pruebas focalizadas durante la implementación y evita repetir la suite completa sin cambios relevantes. Nunca elimines ni debilites pruebas para conseguir un resultado exitoso.

## Documentación de referencia

- Este archivo reúne las instrucciones permanentes del proyecto. No mantengas reglas paralelas en `.hermes.md` u otro archivo de agente: si una herramienta necesita su propio punto de entrada, que remita aquí y solo añada instrucciones específicas no contradictorias.
- Usa [el objetivo vigente](docs/IMPLEMENTATION_GOAL.md) para definir alcance y aceptación; actualiza [el estado](docs/IMPLEMENTATION_STATUS.md) con decisiones, evidencia real y verificaciones pendientes. No declares completada una comprobación no realizada.
- Conserva el [README](README.md) como guía de uso y colaboración (ramas por integrante, revisión antes de integrar a `main`, bases locales fuera de Git). El [alcance](docs/alcance.md), el [contrato técnico](docs/contrato_tecnico_entrega2.md) y el [modelo de cuentas](docs/usuarios.md) explican el comportamiento que se debe preservar. Usa el [guion de demostración](docs/guion_demostracion_entrega2.md) para preparar y validar la demo, no para sembrar la base de trabajo.

## Comandos del repositorio

Desde la raíz. Usa `.venv/bin/python` si el entorno local ya está preparado, o `python` dentro de un entorno activado. El README indica Python 3.11+; la dependencia directa de la app se declara en `requirements.txt`.

| Tarea | Comando |
|---|---|
| Preparar el entorno si falta | `python3 -m venv .venv` y `.venv/bin/python -m pip install -r requirements.txt` |
| Ejecutar la aplicación | `.venv/bin/python -m streamlit run main.py` (usa la base predeterminada si no se define `ESTACIONAMIENTOS_DB`) |
| Ejecutar contra una base de pruebas separada | `ESTACIONAMIENTOS_DB=/ruta/absoluta/a/tu/piloto.sqlite3 .venv/bin/python -m streamlit run main.py --server.address 127.0.0.1 --server.port 8502` |
| Ejecutar la suite `unittest` (incluye AppTest) | `.venv/bin/python -m unittest discover -s tests -q` (`-v` en lugar de `-q` para el detalle) |
| Revisar el diff | `git diff --check` |
| Consultar opciones de la demo sin cargar datos | `.venv/bin/python -m src.demo_entrega2 --help` |
| Preparar cuentas locales designadas | Consulta [Developer Mode en el README](README.md#developer-mode-solo-local); usa una base separada y no serialices credenciales. |
| Regenerar el PDF técnico (opcional) | `.venv/bin/python -m pip install -r requirements-docs.txt` y `.venv/bin/python scripts/generar_documento_tecnico.py` |

`main.py` inicializa SQLite, lo que puede escribir en el arranque. No uses `data/estacionamientos.sqlite3` para comprobaciones que puedan mutar datos. La demo documentada exige una ruta inexistente y distinta de la operativa. El CSV histórico no sustituye la disponibilidad real.
