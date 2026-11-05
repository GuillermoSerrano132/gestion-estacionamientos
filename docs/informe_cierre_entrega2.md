# Informe de cierre técnico — Entrega 2

Fecha: 5 de noviembre de 2026
Repositorio: `/Users/chubi/gestion-estacionamientos`, rama `main`

## Estado

Los criterios técnicos comprobados incluyen los seis flujos académicos, recorridos AppTest para B2C/B2B y administración, permisos, persistencia en SQLite temporal, equidad, recuperación del propietario y escenarios 22/28, 35/28 y concurrencia para la última plaza. Tras integrar B2C, la suite local ejecutó 101 pruebas aprobadas el 5 de noviembre de 2026. Esto no sustituye la demostración oral ni valida compromisos económicos/académicos cuyo informe fuente no está disponible.

La primera revisión independiente detectó que la inicialización podía renombrar el propietario existente con ID 1. Se eliminó esa mutación; el test de regresión pasa en este checkout. El revisor de seguimiento recibió un worktree incompleto (no contenía varios módulos B2B y ejecutó sólo 34 pruebas), por lo que su afirmación de que la mutación seguía presente contradice la inspección del checkout y no se cuenta como revisión del estado final. No hubo una segunda revisión independiente válida después de la corrección.

## Cobertura de funcionalidades y evidencia

| Rúbrica | Funcionalidad / regla | Evidencia comprobada | Estado |
|---|---|---|---|
| Obligatoria — propietario | Liberar/bloquear; prioridad y contingencia | AppTest de propietario; pruebas de disponibilidad, reubicación/cancelación, devolución contable, historial y rollback. | Implementada y probada |
| Propia — propietario | Participación B2B voluntaria por espacio | UI activa/inactiva; pruebas de aislamiento, idempotencia, historial de oferta y que la adhesión no muta disponibilidad/reservas. | Implementada y probada |
| Obligatoria — cliente | Solicitar/cancelar o liberar | AppTest cubre solicitud particular sin convenio, asignación y validación de acceso; servicios también verifican cancelación de solicitud y reserva. No hay cobro real. | Implementada y probada |
| Propia — cliente | Administrar conductor/vehículo y autorización externa | AppTest registra conductor/vehículo y crea autorización pendiente; servicios verifican cuenta, patente, referencia externa y vigencia. | Implementada y probada |
| Obligatoria — administrador | Asignar/reasignar | AppTest asigna y reasigna con motivo; pruebas comprueban disponibilidad completa, tipo compatible, no superposición, idempotencia y rollback ante fallo de auditoría. | Implementada y probada |
| Propia — administrador | Empresas y convenios | AppTest crea empresa, convenio en borrador y lo activa; pruebas cubren rol, fechas, solapamiento, transiciones y cupo concurrente. | Implementada y probada |
| Regla común | Doble validación del acceso | AppTest registra acceso correcto y prueba de patente incorrecta; servicio también rechaza conductor desconocido/inactivo, autorización o período inválido. | Implementada y probada |
| Regla común | Equidad por utilización relativa | Helper integrado a asignación; pruebas para ventana de 30 días, unión de oferta, segmentos reasignados, historial insuficiente y desempates. | Implementada y probada |
| Persistencia/historial | Migración, operaciones, eventos e idempotencia | Pruebas de backup, repetibilidad, rollback DDL, conservación de datos legados, `integrity_check`, `foreign_key_check` y relectura tras `inicializar()`. | Implementada y probada |
| Capacidad | 22 solicitudes/28 plazas y 35/28 | En fixtures: 22 asignadas de 22; con 35 solicitudes y 28 plazas, máximo 28 asignadas y 7 pendientes. Prueba de dos asignaciones simultáneas para la última plaza: una asignada y otra sin espacio. | Probada; no activa límite general de 28 |
| Documento | Documento técnico breve | `docs/documento_tecnico_entrega2.md` describe arquitectura, funciones, reglas, tablas y pendientes; creado separado del contrato interno. | Preparado; revisar paginación al exportar |
| Demostración | Datos y defensa | `src/demo_entrega2.py` genera base separada sin credenciales predefinidas; `docs/guion_demostracion_entrega2.md` cubre las seis operaciones, contingencia, acceso inválido y reinicio. | Preparado; el equipo aún debe ejecutar la presentación |

## Archivos del trabajo

Módulos y punto de entrada:
- `.gitignore` — excluye el directorio local `.worktrees/`.
- `main.py` — delegación por rol y acceso a UI de cliente/administrador.
- `src/database.py` — migración B2B aditiva y respaldada; ahora conserva nombres existentes.
- `src/cliente.py`, `src/ui_cliente.py` — activos, autorizaciones, solicitudes y cancelación cliente.
- `src/propietario_b2b.py` — participación voluntaria e historial de oferta.
- `src/propietario.py` — disponibilidad autenticada e integración de contingencias corporativas, preservando reglas legadas.
- `src/administrador_convenios.py`, `src/administrador_reservas.py` — convenios, confirmación externa, asignación, reasignación, acceso y consulta de destinos voluntarios.
- `src/equidad.py` — ranking determinista por propietario.
- `src/demo_entrega2.py` — generador de fixture aislado con usuarios introducidos por el operador.

Pruebas añadidas/actualizadas:
- `tests/test_acceso.py`
- `tests/test_administrador_convenios.py`
- `tests/test_administrador_reservas.py`
- `tests/test_cambio_propietario_autenticado.py`
- `tests/test_cliente.py`
- `tests/test_database_migraciones.py`
- `tests/test_demo_entrega2.py`
- `tests/test_equidad.py`
- `tests/test_oferta_historica.py`
- `tests/test_propietario_b2b.py`
- `tests/test_propietario_corporativo.py`

Documentación:
- `docs/contrato_tecnico_entrega2.md` — contrato aprobado y trazabilidad a la implementación.
- `docs/documento_tecnico_entrega2.md` — documento para la entrega.
- `docs/guion_demostracion_entrega2.md` — pasos de demostración y defensa.
- `docs/plan_entrega2.md` — diagnóstico inicial, marcado como histórico.

## Pruebas ejecutadas

Comando usado con el entorno del proyecto:

    /Users/chubi/.hermes/cache/scratch/parking-venv/bin/python -m unittest discover -s tests -v

Resultado tras integrar la equidad común B2C/B2B y contingencias particulares: `Ran 102 tests ... OK` el 5 de noviembre de 2026. También pasaron:

    /Users/chubi/.hermes/cache/scratch/parking-venv/bin/python -m compileall -q src tests
    git diff --check

Las pruebas Streamlit imprimen advertencias de `missing ScriptRunContext` propias de ejecución AppTest; no hubo errores de test. Se añadieron pruebas de concurrencia para la última plaza, rollback de reasignación ante fallo de auditoría, y preservación del nombre de propietario existente.

Además, se inició Streamlit en `127.0.0.1:8511` con `ESTACIONAMIENTOS_DB` apuntando a una base vacía aislada en scratch. El navegador cargó la pantalla de inicio de sesión y el endpoint de salud respondió `200/ok`; la DB creada reportó migración 1, `integrity_check=ok` y `foreign_key_check=[]`. El proceso se detuvo después. El recorrido autenticado de roles se probó con AppTest, no manualmente en ese servidor.

## Fallos conocidos y decisiones pendientes

- No se localizó el informe real de primera entrega; `Primera Entrega.pdf` es la pauta. Por eso no se puede certificar que las tres funcionalidades propias B2B sean las que el equipo propuso originalmente ni cotejar los compromisos económicos.
- La tarifa de $1.000/bloque y reparto 65/15/20 se presentan sólo como estimación provisional no cobrable/no confirmada. No hay cobros ni pagos reales.
- La cancelación del cliente conserva el monto y deja liquidación pendiente de verificación; las reglas propuestas de cancelación, uso efectivo y devolución no se declaran compromiso final.
- No se activa un límite global de 28 plazas ni el umbral 75 %. La capacidad por convenio es su cupo contractual configurable y separado.
- La autorización empresarial del fixture demo es simulada. En operación, la empresa debe confirmar fuera del sistema y el administrador registrar evidencia de referencia.
- La suite usa bases temporales. No se migró ni reescribió la base operativa del usuario durante estas pruebas. Antes de usarla en una base con datos reales, conservar el backup automático y verificarlo.
- El primer revisor reportó que su entorno no tenía Streamlit y no pudo importar AppTest; el entorno del proyecto sí ejecutó las pruebas UI. El intento de revisión post-fix se ejecutó sobre un worktree incompleto, no sobre este checkout; la suite local actual es la evidencia válida de regresión, pero no hubo revisor externo válido posterior a la corrección.

## Cobertura de rúbrica (sin asignar puntaje)

- Funcionalidades obligatorias, 30: seis operaciones ejecutadas en AppTest/servicios; evidencia automatizada disponible.
- Funcionalidades propias, 15: operaciones B2B de convenio/autorización y acceso diferenciador; la trazabilidad académica exacta a Entrega 1 queda pendiente por falta del informe fuente.
- Reglas y contingencias, 15: prioridad del propietario, disponibilidad, no superposición, tipo compatible, doble validación y equidad cubiertas; reglas económicas no consolidadas.
- Persistencia e historial, 15: migración, eventos, asignaciones, validaciones e idempotencia persistentes; reinicialización preserva datos.
- Diseño y calidad, 10: separación UI/servicio/persistencia; suite completa y una revisión independiente inicial ejecutadas; el seguimiento externo no pudo revisar el checkout final. Sin commit.
- Documento técnico, 10: documento creado; el equipo debe revisar el número de páginas tras exportarlo al formato final.
- Demostración y defensa, 5: datos y guion reproducibles preparados; la presentación real debe ser ejecutada por el equipo.

No se hizo commit ni push. No se borraron archivos de fuentes ni la base operativa.
