# Banco de defensa — Entrega 2

Use respuestas consistentes con el prototipo. No convertir supuestos económicos o resultados históricos en hechos reales.

1. ¿Por qué una reserva solicitada no ocupa inmediatamente un estacionamiento?

Respuesta: El flujo deja la solicitud en `pending_assignment`; administración la asigna después de revalidar disponibilidad, compatibilidad, convenio/autorización si B2B, cupo y conflictos. Evita prometer una plaza antes de seleccionar un espacio elegible. Es una decisión explícita del prototipo, no una asignación automática.

2. ¿Cómo se impide reservar dos veces la misma plaza?

Respuesta: Las operaciones soportadas validan intervalos semiabiertos `[inicio, término)` y toda la disponibilidad en una transacción de escritura SQLite `BEGIN IMMEDIATE`. Las asignaciones y conflictos se revisan dentro del servicio antes de confirmar. SQLite no impone por sí solo una exclusión arbitraria de intervalos; acceso SQL directo al archivo no queda cubierto por la autorización del prototipo.

3. ¿Puede un cliente mantener dos reservas solapadas para el mismo vehículo?

Respuesta: El servicio revisa solicitudes pendientes y reservas confirmadas vigentes tanto B2B como B2C antes de aceptar una nueva. La validación no depende del formulario. Hay pruebas que rechazan conflictos del vehículo. No se debe confundir esta regla con la exclusión entre plazas.

4. ¿Qué ocurre si el propietario necesita recuperar la plaza después de confirmar una reserva?

Respuesta: Su prioridad se conserva. El servicio de bloqueo intenta reubicar en un espacio del mismo tipo, disponible durante el período restante y, para B2B, voluntariamente participante. Si no encuentra destino, registra cancelación y liquidación/devolución contable según la modalidad; no realiza transferencia de dinero.

5. ¿Qué impide que un convenio sea solo una pantalla administrativa?

Respuesta: El servicio exige convenio/empresa vigentes y autorización activa de conductor+vehículo, aplica vigencia y cupo concurrente, requiere participación corporativa de la plaza y valida bloques liberados. Suspender un convenio impide nuevas operaciones cubiertas. El flujo B2C sigue siendo distinto: no usa convenio ni autorización empresarial.

6. ¿Cómo se autoriza a un trabajador si no hay cuenta de empresa?

Respuesta: La empresa confirma por canal externo; administración registra en el sistema el estado y una referencia de esa confirmación. Es un control manual trazable, no una integración ni verificación independiente. El cliente puede solicitar/consultar, pero no autoaprobarse.

7. ¿La equidad garantiza que cada propietario reciba los mismos ingresos?

Respuesta: No. El ranking intenta distribuir oportunidades entre espacios elegibles usando utilización relativa del propietario y, cuando la historia observada es insuficiente, minutos observables y desempates deterministas. Nunca invalida compatibilidad, disponibilidad, preferencias o prioridad del propietario. No garantiza igualdad ni ingresos mínimos; no hay fondo común ni reparto económico transversal.

8. ¿Por qué no se aplica el 75% histórico ni el límite 28?

Respuesta: Los archivos académicos disponibles incluyen la pauta de Entrega 1, no el informe de resultados del equipo. El umbral y la cifra aparecen en notas/antecedentes del proyecto, pero la pauta no los define como reglas obligatorias ni permite reconstruir su interpretación. El 28 se usa como escenario de pruebas de capacidad; los convenios tienen cupos propios. Se requiere cotejo del informe original antes de afirmar la política.

9. ¿La tarifa de $1.000 y el reparto 65/15/20 son cifras verificadas?

Respuesta: El código los conserva como referencias de cálculo/metadatos, pero la app indica que no son cobro ni liquidación real. La pauta de Entrega 1 pide al equipo justificar una política, no fija esos porcentajes. El informe original no está en el checkout; por tanto, falta confirmar si fueron los valores presentados y cómo se definió ingreso bruto/neto, pagador y redondeo.

10. ¿Cómo se calcula ingreso neto del propietario?

Respuesta: El prototipo no procesa pagos ni liquida ingresos netos. No descuenta comisiones, impuestos, costos, devoluciones ni impagos reales. Los porcentajes de referencia no deben presentarse como dinero recibido por los propietarios.

11. ¿Qué aporta SQLite transaccional?

Respuesta: Cada mutación principal escribe el cambio, auditoría e idempotencia en una transacción; `BEGIN IMMEDIATE` serializa escritores y las claves foráneas mantienen referencias válidas. Si falla una validación o escritura, se revierte. Las pruebas usan DB temporales y verifican reapertura, rollback e integridad.

12. ¿Qué ocurre si Streamlit se reinicia?

Respuesta: Cuentas, solicitudes, reservas, convenios, asignaciones y eventos permanecen en SQLite. La sesión de login puede requerir volver a autenticarse; su estado no es la fuente de verdad operacional. La demo debe usar la misma ruta `ESTACIONAMIENTOS_DB` tras reiniciar.

13. ¿El control de acceso físico está automatizado?

Respuesta: No. Una persona autorizada registra una decisión de acceso comparando la reserva, conductor y patente. No hay cámara, sensor, barrera ni detección automática. Llegada anticipada, retrasos, ausencias o daños requieren observación/proceso humano y políticas externas; el sistema no presume esos hechos ni impone multas automáticas.

14. ¿Qué respuesta da el sistema ante una acusación de daño, vandalismo o uso indebido?

Respuesta: No existe un motor de reputación, sanción o indemnización. No debe penalizarse automáticamente una acusación no verificada. El prototipo solo conserva operaciones y cambios que las funciones cubiertas registran; investigación, evidencia, seguros y resolución deben definirse en un procedimiento humano/contractual antes de una evolución.

15. ¿Cuál es la principal limitación académica actual?

Respuesta: La pauta simplificada y el código están disponibles, pero no el informe real/ZIP de Entrega 1 que determina qué funciones propias y cifras económicas aprobó el equipo. Las tres funciones propias que se defenderán son registro del propietario, gestión de vehículos/conductores del cliente y validación de acceso por administración; su trazabilidad exacta debe confirmarse con el equipo/docente. B2B se presenta como ampliación, no como sustituto.

16. ¿Qué demuestra el caso de 35 solicitudes y 28 espacios?

Respuesta: Que, bajo ese fixture, se asignan como máximo las plazas disponibles y las restantes quedan pendientes; no prueba que 28 sea límite universal del negocio. La prueba de concurrencia aparte comprueba que dos asignaciones simultáneas no ocupan la última plaza ambas.

17. ¿Por qué se dejó fuera pagos y penalizaciones?

Respuesta: La pauta no exige pagos reales y el equipo no dispone aquí de reglas contractuales validadas para liquidar cancelaciones, daños o sanciones. El prototipo mantiene estimaciones y eventos de estado sin mover dinero ni inferir incumplimientos físicos.

18. ¿Qué falta para cerrar la entrega académica?

Respuesta: Incorporar/cotejar el informe de primera entrega para validar funciones propias, tarifa, reparto y umbrales; el PDF técnico ya se verificó en dos páginas A4; realizar la demostración en vivo desde una base limpia, recorriendo seis operaciones, un intento inválido y persistencia tras reinicio. La reasignación administrativa expuesta es corporativa, no B2C.
