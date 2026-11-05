# Guion de demostración y defensa — Entrega 2

Duración sugerida: 7–9 minutos. Usar sólo la base separada de demo; contiene personas, empresa, patente y operación ficticias. No ejecutarlo sobre la base de trabajo.

## Preparación

Desde la raíz del repositorio, crear la base aislada y las cuentas propias (el generador pide contraseñas sin mostrarlas):

    python -m src.demo_entrega2 --db data/demo_entrega2.sqlite3

Luego iniciar Streamlit apuntando a esa misma base:

    ESTACIONAMIENTOS_DB=data/demo_entrega2.sqlite3 streamlit run main.py

La empresa, convenio y autorización activa del fixture son simulados. La base incluye dos solicitudes pendientes para mañana de 10:00 a 11:00 y una reserva vigente de dos horas para probar acceso ahora. La tarifa permanece marcada como estimación no cobrable. La reserva inmediata puede vencer dos horas después de preparar la demo; si eso ocurre, regenerar una base limpia y empezar de nuevo.

## Recorrido

1. Propietario — adhesión voluntaria (aprox. 1 min)
   - Iniciar sesión como `demo_propietario` con la contraseña creada en preparación.
   - Abrir “Participación corporativa”, elegir `DEMO-B2B-01` y cambiar a inactiva; guardar. Volver a activa y guardar.
   - Explicar que la participación no libera horarios ni desplaza reservas y que cada cambio deja evento histórico.

2. Propietario — liberar/bloquear (aprox. 1 min)
   - En “Liberar / bloquear”, elegir `DEMO-B2B-01` y bloquear un período libre para mañana de 12:00 a 12:30; confirmar.
   - Liberar el mismo período. Verificar en disponibilidad/historial que quedó liberado.
   - Explicar que el propietario mantiene prioridad y que un bloqueo sobre reserva activa intenta reubicar o registra cancelación/devolución contable según el caso.

3. Cliente — perfil y autorización (aprox. 1 min)
   - Iniciar sesión como `demo_cliente`. Mostrar conductor, vehículo y autorización de demo activa.
   - Agregar un segundo conductor y vehículo, solicitar autorización para el convenio y mostrar que comienza pendiente; el cliente no puede autoaprobarse.
   - Cerrar sesión y entrar como administrador para registrar la respuesta externa de prueba con referencia explícitamente ficticia; regresar al cliente y mostrar el estado actualizado.

4. Cliente — solicitud/cancelación (aprox. 1 min)
   - Mostrar las dos solicitudes pendientes del fixture para el mismo período. Aclarar que todavía no ocupan plazas.
   - En el cliente, crear una solicitud nueva y cancelarla antes de asignación; no se crea reserva ni movimiento de dinero. Mantener las dos solicitudes presembradas para el flujo de asignación.

5. Administrador — convenios (aprox. 1 min)
   - Iniciar sesión como `demo_admin`.
   - Mostrar empresa/convenio del fixture; si se desea demostrar mutación, crear otra empresa y un convenio en borrador y activarlo. No alterar el convenio usado por las solicitudes pendientes.
   - Explicar que la suspensión impide nuevas solicitudes, pero no borra reservas confirmadas.

6. Administrador — asignar y reasignar (aprox. 1–2 min)
   - En “Asignaciones y acceso”, asignar una de las dos solicitudes pendientes. Verificar que se crea reserva confirmada y una asignación histórica.
   - Reasignarla a la otra plaza (`DEMO-B2B-02` si la primera fue `DEMO-B2B-01`, o a la inversa), con motivo “contingencia de demostración”. El período y monto estimado se conservan; se registran origen y destino.
   - La solicitud restante debe seguir pendiente; no se debe asignar más de una reserva simultánea a la misma plaza.

7. Administrador — doble validación y caso inválido (aprox. 1 min)
   - Seleccionar la reserva vigente de `DEMO-B2B-02`, ingresar ID de `Conductor Demo` y patente `DEMO123`; validar ingreso y mostrar resultado admitido.
   - Repetir con patente incorrecta; mostrar denegación con motivo registrado. La validación del edificio es separada de la autorización empresarial.

8. Persistencia (30 s)
   - Detener Streamlit y volver a iniciarlo con la misma variable `ESTACIONAMIENTOS_DB`.
   - Ingresar como administrador y mostrar convenio, solicitud/reserva, asignación y validaciones conservados.

## Explicación técnica breve

- SQLite con migración corporativa aditiva, copia de seguridad previa, transacciones y claves idempotentes.
- Los servicios vuelven a validar actor, autorización, vigencia, disponibilidad, capacidad y no superposición; la UI no es la frontera de seguridad.
- La equidad opera por propietario con historial observable de oferta/uso en ventana móvil de 30 días; no se usa el CSV histórico como disponibilidad actual.
- No se procesan pagos. Tarifa de referencia, reparto y políticas de cancelación siguen pendientes de contraste con el informe original.
- Los escenarios automatizados 22/28 y 35/28 demuestran capacidad bajo esos datos, pero no activan un límite general de 28.

## Comandos de verificación

    python -m unittest discover -s tests -v
    python -m compileall -q src tests
    git diff --check

No declarar la demostración completa si alguna operación queda sólo en código o si la base no conserva los estados después de reiniciar.
