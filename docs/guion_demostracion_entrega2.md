# Guion de demostración y defensa — Entrega 2

Usar exclusivamente una base separada de demostración con personas, empresa y patente ficticias. No ejecutar el generador ni la aplicación de demo sobre `data/estacionamientos.sqlite3`.

## Preparación

Desde la raíz del repositorio, indicar una ruta de archivo que todavía NO exista y crear las tres cuentas de demo (el generador pide contraseñas sin mostrarlas; NO usar la base operativa):

    .venv/bin/python -m src.demo_entrega2 --db data/demo_entrega2.sqlite3

Luego iniciar Streamlit apuntando a esa misma base:

    ESTACIONAMIENTOS_DB=data/demo_entrega2.sqlite3 .venv/bin/streamlit run main.py

El fixture ofrece `DEMO-B2C-01` y vehículo `DEMOP01` para mañana de 14:00 a 15:00 (sin solicitud B2C precreada), dos solicitudes B2B pendientes de 10:00 a 11:00 y una reserva B2B vigente de dos horas para validar acceso ahora. La empresa/autorización B2B son ficticias; no se cobra. Si vence el acceso, preparar otra base nueva; la CLI rechaza cualquier archivo SQLite existente y la ruta operativa predeterminada.

## Recorrido

1. Propietario — función propia: registrar estacionamiento
   - Iniciar sesión como `demo_propietario` con la contraseña creada en preparación.
   - En “Mis estacionamientos”, registrar `DEMO-EXTRA-01`, ubicación “Sector demo” y tipo Estándar. Verificar que aparece sin disponibilidad por defecto.

2. Propietario — obligatoria: liberar/bloquear
   - En “Gestionar disponibilidad”, elegir `DEMO-EXTRA-01`; liberar mañana de 12:00 a 12:30, y luego bloquear ese mismo bloque con confirmación.
   - Comprobar en cuadrícula/historial que el bloque quedó bloqueado. No tocar `DEMO-B2C-01` entre 14:00 y 15:00 ni `DEMO-B2B-01/02` de 10:00 a 11:00.

3. Cliente — función propia: gestionar activos
   - Iniciar sesión como `demo_cliente`. En “Vehículos y conductores”, agregar un conductor y un vehículo ficticio nuevo; guardar un cambio de nombre o estado y comprobar que se refleja.
   - La patente `DEMOP01` ya está registrada para el recorrido particular; no necesita autorización de empresa.

4. Cliente — obligatoria: solicitar reserva particular
   - En “Reservar”, conservar “Particular”; seleccionar vehículo `DEMOP01`, mañana a las 14:00, duración 1 hora. Revisar y enviar.
   - “Mis reservas” muestra la solicitud pendiente: todavía no ocupa plaza. No cancelarla hasta que administración la asigne.

5. Administrador — asignación particular
   - Iniciar sesión como `demo_admin`.
   - En “Solicitudes particulares” comprobar la nueva solicitud; en “Asignaciones” seleccionarla y ejecutar los cuatro pasos. Verificar confirmación en `DEMO-B2C-01` y el historial.

6. Cliente — cancelación de reserva confirmada
   - Volver como `demo_cliente`; “Mis reservas” → cancelar la reserva particular recién asignada con motivo. Comprobar estado “Cancelada”, sin afirmar devolución o cobro automático.

7. Administrador — reasignación por contingencia (obligatoria)
   - Como `demo_admin`, en “Asignaciones” asignar una solicitud corporativa pendiente de 10:00 a 11:00; reasignar la reserva al otro espacio B2B compatible, con motivo “contingencia de demostración”. Comprobar origen/destino e historial. Esta reasignación administrativa es B2B; la UI no ofrece reasignación administrativa de reserva B2C.

8. Administrador — función propia e intento inválido
   - En “Validar acceso” seleccionar la reserva B2B ya vigente de `DEMO-B2B-02`, introducir ID de `Conductor Demo` mostrado en el fixture y patente `DEMO123`; registrar admisión.
   - Repetir con patente incorrecta; mostrar denegación registrada. No se controla una barrera física.

9. Diferenciador opcional B2B (no atribuir a Hito 1 sin informe)
   - Propietario: “Participación corporativa” activa/inactiva sin liberar horario. Cliente: “Convenios empresariales” solicita autorización. Administración: “Empresas y convenios · B2B” y “Autorizaciones · B2B” gestionan vigencia y confirmación externa simulada.

10. Persistencia
   - Detener Streamlit y volver a iniciarlo con la misma variable `ESTACIONAMIENTOS_DB`.
   - Ingresar como administrador y mostrar solicitud/reserva particular cancelada, convenio, reasignación y validaciones conservadas.

## Explicación técnica breve

- SQLite con migración corporativa aditiva, copia de seguridad previa, transacciones y claves idempotentes.
- Los servicios vuelven a validar actor, autorización, vigencia, disponibilidad, capacidad y no superposición; la UI no es la frontera de seguridad.
- La equidad opera por propietario con historial observable de oferta/uso en ventana móvil de 30 días; no se usa el CSV histórico como disponibilidad actual.
- Obligatorio: liberar/bloquear, reservar/cancelar y asignar/reasignar. Propias propuestas: registrar estacionamiento, gestionar activos y validar acceso; cada una muta estado. B2B es ampliación separada. El informe final de Hito 1 falta y su trazabilidad exacta debe revisarse.
- No se procesan pagos. Tarifa de referencia, reparto y políticas de cancelación siguen pendientes de contraste con el informe original.
- Los escenarios automatizados 22/28 y 35/28 demuestran capacidad bajo esos datos, pero no activan un límite general de 28.

## Comandos de verificación

    .venv/bin/python -m unittest discover -s tests -v
    .venv/bin/python -m compileall -q src tests
    git diff --check

No declarar la demostración completa si alguna operación queda sólo en código o si la base no conserva los estados después de reiniciar.
