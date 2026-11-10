# Datos preparados para revisión

Generados el 10-11-2026 a las 13:21:12, hora local del equipo.
Base: `datos_revision.sqlite3`. Todos los datos y credenciales son ficticios para evaluación.

## Cuentas

| Rol | Usuario | Contraseña de prueba |
| --- | --- | --- |
| administrador | `demo_admin` | `DemoAdmin2026!` |
| cliente | `demo_cliente` | `DemoCliente2026!` |
| propietario | `demo_propietario` | `DemoPropietario2026!` |

## Contenido para revisar

- Tres estacionamientos: DEMO-B2B-01, DEMO-B2B-02 y DEMO-B2C-01.
- Una empresa y un convenio vigentes; conductor Conductor Demo y autorización empresarial simulada DEMO-EXT-001.
- Vehículos DEMO123 (corporativo) y PART123 (particular), asociados al cliente de prueba.
- B2B el 11-11-2026: solicitud pendiente de 10:00 a 11:00, otra cancelada en ese horario y reserva confirmada de 11:00 a 12:00.
- B2C el 11-11-2026: solicitud pendiente de 12:00 a 13:00, reserva confirmada de 13:00 a 14:00 y solicitud cancelada de 14:00 a 15:00.
- Reserva corporativa para probar acceso el 10-11-2026, de 13:00 a 15:00; reserva ID 1, conductor ID 1, patente DEMO123.
- Historial de disponibilidad, solicitudes, cancelaciones y asignaciones. No hay pagos reales.
- El CSV adjunto permite revisar horarios y estados sin abrir SQLite.

## Abrir en Windows

Desde la raíz del proyecto, en PowerShell:

```powershell
$env:ESTACIONAMIENTOS_DB = 'preparacion_entrega/datos_revision.sqlite3'
.\.venv-windows\Scripts\python.exe -m streamlit run main.py
```

Abre http://localhost:8501. Si ya hay un servidor en esa terminal, detenlo primero con Ctrl+C y vuelve a abrirlo con estos comandos.

## Recorrido de revisión

1. Propietario: revisar los tres espacios, adhesión B2B y disponibilidad de mañana. Liberar y volver a bloquear un horario libre posterior a las 15:00 para probar ambas acciones.
2. Cliente: revisar vehículos, autorización, solicitudes pendientes, confirmadas y canceladas de ambas modalidades.
3. Administrador: revisar empresa y convenio; asignar la solicitud pendiente de 10:00 y reasignarla al otro espacio B2B con un motivo.
4. Administrador: validar acceso de la reserva inmediata con conductor y patente indicados; probar después una patente incorrecta y revisar el rechazo.
5. Cliente: cancelar la reserva particular de 13:00 a 14:00 y comprobar el cambio de estado.
6. Propietario: bloquear el espacio asignado a una reserva B2B futura y comprobar su reubicación; bloquear también la alternativa para comprobar la cancelación sin destino disponible.
7. Cerrar y volver a abrir el sistema con la misma base; verificar que conserva los cambios.

Las pruebas de este recorrido modifican esta copia. Para repetirlo desde el principio, genera otra base con nombre nuevo:

```powershell
.\.venv-windows\Scripts\python.exe preparacion_entrega/preparar_datos.py --db preparacion_entrega/segunda_revision.sqlite3
```

Las fechas quedan fijas al crear la base. Para demostrar otro día, vuelve a generarla con otro nombre. El acceso solo se admite dentro del período indicado; no se prolonga al reiniciar.

Para volver a la base habitual, detén el servidor, ejecuta `Remove-Item Env:ESTACIONAMIENTOS_DB -ErrorAction SilentlyContinue` y abre Streamlit nuevamente.
