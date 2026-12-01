# Auditoría de preparación académica — Entrega 2

## Preservación Git

- Rama creada: `entrega2-academica`, desde `07891ea` (punta de `main` al inicio). Se conservó el árbol local modificado al cambiar de rama; `main` y `origin/main` no se modificaron. No hubo `reset`, `clean`, `push` ni merge.
- Antes de cambiar de rama se guardaron el diff binario y el paquete de archivos sin seguimiento en `/Users/chubi/.hermes/cache/scratch/entrega2-respaldo/` (respaldo local, no entregable ni estable entre máquinas). Se verificaron sus hashes SHA-256. Los PDF/XLSX originales ignorados y la base operacional permanecen intactos.
- Cambios ya existentes incluidos: 15 archivos modificados y archivos sin seguimiento de UI cliente/propietario, pruebas, documentación, PDF y tema Streamlit. La rama académica suma la navegación administrativa y la demo B2C, aclaraciones documentales, generador PDF y patrones de ignore.
- `e73c376` fue examinado: cambia `docs/alcance.md` y `docs/usuarios.md`; su afirmación de falta de PDFs provenía de un worktree sin los originales ignorados, pero aquí los archivos están presentes. No se hizo cherry-pick ni merge de ese commit porque los documentos locales ya tenían cambios posteriores. Sus diferencias se compararon antes de decidir.

## Fuentes y rúbrica

Se leyeron íntegramente la propuesta simplificada (5 páginas), las instrucciones de la primera entrega (9 páginas) y la hoja de rúbrica (criterios de 30/15/15/15/10/10/5 puntos). `Primera Entrega.pdf` es una pauta, NO el informe entregado por el equipo. Faltan el informe/maqueta finales y `Primer_Entregable.zip`; las fuentes PDF/XLSX locales están ignoradas por Git y deberán aportarse separadamente si el evaluador exige anexos. La matriz enlaza requisitos con código, pruebas y límites de evidencia.

Propias académicas propuestas: registro de estacionamiento por propietario, gestión de vehículo/conductor por cliente y decisión manual de acceso por administración. Son operaciones persistidas, no meras consultas. Su correspondencia exacta al Hito 1 no puede acreditarse sin el informe original. Convenios, participación B2B y autorizaciones empresariales son una ampliación, no una sustitución de esas funciones.

## Archivos y dependencias

- Eliminados: ninguno. Los módulos de UI cliente anteriores no son importados por `main.py` actualmente, pero se conservaron para compatibilidad y para no retirar flujos indirectos sin un acuerdo de eliminación. `src/demo.py` se usa en `tests/test_acceso.py`; las migraciones y el CSV histórico también se conservan.
- Reorganización física: ninguna. La separación B2C/B2B es de navegación/presentación; no se modificó esquema de negocio ni se trasladaron datos operacionales. `scripts/generar_documento_tecnico.py` y `requirements-docs.txt` son herramientas opcionales para reproducir el PDF.
- `.gitignore` excluye entornos, caches, secretos Streamlit, SQLite/auxiliares y temporales. El tema claro de `.streamlit/config.toml` sí se versiona; el archivo local de secretos no.
- Dependencia de ejecución: Streamlit declarada en `requirements.txt`. Exportación opcional: ReportLab en `requirements-docs.txt`. Las funciones propias usan biblioteca estándar y dependencias existentes.
- `docs/informe_cierre_entrega2.md` se marca histórico: sus 103 pruebas y PDF anterior no son el cierre de esta rama. Notas de evaluación UI, piloto y contrato se conservan como documentación interna, no como promesas de producto.

## Verificación

- Línea base antes de limpieza: `python -m unittest discover -s tests -v` → 113 pruebas, OK.
- Primera pasada tras navegación y demo: 114 pruebas, OK. Luego se agregaron regresiones para corregir hallazgos de revisión independiente. Incluye AppTest de los tres roles, aislamiento por rol, B2C solicitud/asignación/cancelación en SQLite temporal, B2B convenio/asignación/reasignación/acceso, prioridad del propietario, no superposición, migraciones y reinicio. Los avisos `missing ScriptRunContext` provienen de AppTest en modo sin servidor.
- La revisión independiente detectó cuatro regresiones antes del commit: asistente de asignación sin reinicio tras éxito, período de propietario limitado a un día, expiración de autorización oculta y CLI demo sin rechazo de base existente. Se corrigieron con pruebas de regresión de asignación consecutiva, período entre dos fechas, expiración y rechazo de SQLite existente. La selección de vencimiento está fuera del formulario para que Streamlit rerenderice los campos opcionales.
- Ejecución final después de las correcciones: `source .venv/bin/activate && python -m unittest discover -s tests -v` → 116 pruebas, OK. La CLI creó en una base temporal tres cuentas y tres espacios; `PRAGMA integrity_check=ok`. La segunda invocación sobre el mismo archivo terminó con rechazo y el número de cuentas quedó inalterado.
- El seguimiento independiente observó una carrera entre comprobar existencia y abrir el SQLite. La CLI ahora reserva atómicamente el nombre con `O_CREAT|O_EXCL` y permisos 0600 antes de inicializar; se añadieron pruebas de colisión concurrente y de ruta operativa predeterminada, además de aclarar que el destino debe ser inexistente.
- Verificación definitiva tras esa corrección: 118 pruebas, OK; importaciones y `compileall`, OK; PDF regenerado y verificado de 2 páginas A4. La creación exclusiva se prueba con colisión simulada y sin tocar el archivo creado por el proceso concurrente.
- `python -m compileall -q main.py src tests scripts` y importación de módulos activos: OK.
- `git diff --check`: OK antes del commit.
- PDF regenerado desde Markdown: 2 páginas A4 con texto extraíble; se renderizaron y revisaron ambas, sin cortes ni superposiciones observados.

## Riesgos restantes y alcance de la demostración

1. No se puede certificar RN05 ni la identidad de las tres funciones propias respecto al informe real del grupo sin obtenerlo. Los valores $1.000, 65/15/20, 75 % y 28 no deben presentarse como compromisos confirmados del Hito 1.
2. La reasignación administrativa es B2B; una reserva B2C puede recuperarse mediante el bloqueo del propietario, pero no hay pantalla administrativa para reasignarla. No se añadió esa funcionalidad fuera del alcance de limpieza solicitado. Si el docente exige reasignación B2C, acordar extensión antes de la defensa.
3. La defensa presencial con seis operaciones y una invalidez debe ejecutarla el equipo; las pruebas y el guion no reemplazan esa presentación. La reserva de acceso de demo vence aproximadamente dos horas después de generar el fixture.
4. Ninguna prueba tocó `data/estacionamientos.sqlite3`; la CLI ahora rechaza archivos existentes y la ruta operativa predeterminada. Ejecutar sobre un nombre nuevo y con las contraseñas introducidas interactivamente. No hay cobros ni barreras reales.

## Ejecución reproducible

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python -m unittest discover -s tests -v
    python -m src.demo_entrega2 --db data/demo_entrega2.sqlite3
    ESTACIONAMIENTOS_DB=data/demo_entrega2.sqlite3 python -m streamlit run main.py

Seguir `docs/guion_demostracion_entrega2.md` para el orden de roles y las horas de demo. La base demo se crea aparte y no se versiona; elegir otro nombre de archivo para repetir la preparación sin tocar datos existentes.
