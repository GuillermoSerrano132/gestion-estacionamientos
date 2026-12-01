# Sistema de diseño — Gestión de Estacionamientos

Mantener el nombre **Gestión de Estacionamientos**, sin inventar una marca comercial. La experiencia es *consumer-first*: el cliente debe poder solicitar una reserva y entender su estado sin conocer el funcionamiento interno. Propietario y administración necesitan una interfaz de gestión con más densidad, no una identidad visual distinta.

## Color y temas

Azul petróleo, turquesa y neutros. Cada token expresa un propósito, no una pantalla. Las parejas de texto/fondo de esta propuesta se deben comprobar nuevamente en los controles renderizados, incluidos foco, selección, hover y estados deshabilitados.

| Token / uso | Claro | Oscuro |
|---|---|---|
| `canvas` · fondo general | `#F8FAFC` | `#0B1718` |
| `surface` · formularios y contenedores | `#FFFFFF` | `#132524` |
| `surface_accent` · área seleccionada o destacada | `#F0FDFA` | `#153532` |
| `sidebar` · navegación de gestión | `#E1EFEC` | `#101F20` |
| `welcome` · fondo / texto de bienvenida | `#103833` / `#F0FDFA` | `#103833` / `#F0FDFA` |
| `text` · texto principal | `#0F172A` | `#F1F5F9` |
| `text_muted` · texto secundario | `#475569` | `#CBD5E1` |
| `action_bg` / `action_fg` · botón primario | `#134E4A` / `#FFFFFF` | `#2DD4BF` / `#042F2E` |
| `link` · enlace de texto | `#134E4A` | `#2DD4BF` |
| `focus` · acento y anillo de foco sobre superficies | `#0D9488` | `#2DD4BF` |
| `border_subtle` · separación decorativa | `#E2E8F0` | `#334B49` |
| `border_control` · límite necesario de un control | `#64748B` | `#94A3B8` |

`#0D9488` y `#2DD4BF` no son colores de texto pequeño sobre fondo claro. En botones, el texto y el fondo son una pareja; si un control nativo impone otro primer plano, ajusta su combinación y mide el resultado. El foco debe distinguirse también junto a un botón del mismo color: admite un espacio o contorno de dos tonos.

| Estado semántico | Texto / fondo claro | Texto / fondo oscuro | Ejemplos de etiquetas |
|---|---|---|---|
| Éxito | `#166534` / `#F0FDF4` | `#BBF7D0` / `#14532D` | Disponible, Confirmada, Guardado |
| Advertencia | `#854D0E` / `#FEF9C3` | `#FEF08A` / `#422006` | Pendiente de asignación, Requiere intervención |
| Error/restricción | `#991B1B` / `#FEF2F2` | `#FECACA` / `#450A0A` | Bloqueado, Acceso denegado, Error de validación |
| Información | `#1E40AF` / `#EFF6FF` | `#BFDBFE` / `#172554` | Reservado en cuadrícula, Información |
| Neutro | `#475569` / `#F1F5F9` | `#E2E8F0` / `#1E293B` | Sin declarar, Finalizada, Cancelada |

No uses color como única señal; añade una etiqueta inequívoca, también en cuadrículas y leyendas. Los tokens no cambian los estados persistidos ni sus transiciones. Aplica claro y oscuro en todas las vistas, incluidas las de acceso, navegación, tablas, mensajes y superficies auxiliares. Objetivo [WCAG 2.2 AA](https://www.w3.org/TR/WCAG22/): contraste mínimo 4,5:1 para texto normal, 3:1 para texto grande y 3:1 para límites visuales necesarios de controles y gráficos. Comprueba teclado, foco visible, etiquetas accesibles y orden de lectura; el contraste de tokens por sí solo no acredita conformidad.

## Tipografía, composición y adaptación

- Inter cuando esté disponible de forma compatible; en su defecto, `system-ui`, `-apple-system`, `Segoe UI`, `sans-serif`. Preferir fuentes locales o del sistema antes de introducir recursos externos.
- Escala orientativa en `rem`: título de página 1,75–2 / peso 650–700; sección 1,25–1,5 / 600; cuerpo y controles 1 / 400–500; metadatos 0,875. Cuerpo con interlineado cercano a 1,5. Un encabezado principal por vista; no repetirlo en un banner ni encima del formulario.
- Usa un ritmo de espaciado de 4, 8, 12, 16, 24 y 32 px, esquinas de 8–12 px y separación por superficies o bordes sutiles. Evita espacios vacíos excesivos, tarjetas anidadas, sombras fuertes, gradientes y animaciones innecesarias. Sustituye la apariencia genérica de Streamlit con composición y jerarquía, no ocultando controles útiles mediante CSS global.
- Formularios de acceso de hasta ~440 px y formularios de una columna de hasta ~640 px cuando la API lo permita; aprovecha el ancho en tablas y cuadrículas. En móvil, apila campos y acciones en orden de lectura. En tablet, usa dos columnas solo si ambas siguen siendo legibles. Deja el desplazamiento horizontal dentro de la tabla/cuadrícula si es necesario, no en la página completa. Puntos de revisión sugeridos: 390, 768 y 1440 px.
- Usa un único juego de iconos (SVG propios, iconos nativos o biblioteca ligera justificada), con significado estable. Acompaña las acciones por texto o nombre accesible. No uses emojis como iconografía principal.

## Navegación y cuenta

- **Cliente:** cabecera con sello, nombre del producto y cuenta activa, seguida por enlaces nativos con icono y subrayado de página activa. Los enlaces fluyen a otra fila en móvil. El inicio destaca «Solicitar reserva» y separa accesos rápidos y próximas reservas: hasta tres confirmadas no finalizadas, ordenadas por horario, con un estado vacío que explica la asignación.
- **Propietario y administrador:** navegación lateral contraíble con botones nativos, icono, etiqueta multilínea y página activa destacada; no usar radios. Agrupa «Operación» y «Empresas y convenios». El inicio presenta una tarjeta de tarea principal y otra de consulta o control, antes de los indicadores operativos. No es el dashboard académico de la tercera entrega.
- Muestra página activa y cuenta/rol activos. En un punto claro, ofrece acceso al perfil (puede ser un panel con la identidad actual, sin inventar edición de cuenta), cierre de sesión y un selector de tema accesible. Usa un solo control por función; si se usa el selector nativo, mantenlo alcanzable. La navegación no decide permisos de servicio.
- **Desarrollo local:** panel separado de «Mi perfil», solo cuando el modo es válido. Muestra cuenta y rol activos, marca cuentas validadas y presenta solo la acción que corresponde: validar con contraseña o cambiar a una identidad ya validada. Los errores de validación no deben cambiar la cuenta activa.

## Componentes reutilizables

| Componente | Contrato de presentación |
|---|---|
| Layouts y encabezados | Contenedor de acceso, vista cliente y panel de gestión; título único, descripción opcional y acción primaria. |
| Navegación y cuenta | Estado activo visible, icono con etiqueta, menú de cuenta, cierre de sesión y tema. |
| Botones y formularios | Primario, secundario y acción de riesgo; etiquetas persistentes, ayuda breve, error próximo al campo y confirmación donde ya aplique. Conserva los datos válidos al corregir. |
| Tarjetas de reservas y estacionamientos | Identificador, modalidad o ubicación, período si corresponde, etiqueta de estado y acciones permitidas. Si hay muchas filas, preferir tabla. |
| Etiquetas de estado | Traducción uniforme y contextual del estado real a texto en español, sin confundir solicitud pendiente y reserva confirmada. |
| Indicador de pasos | Número, total y nombre del paso; acompañar con acciones de volver, continuar y confirmar. |
| Mensajes | Éxito, error, advertencia e información con texto específico, resultado real y siguiente acción cuando corresponda. |
| Estados vacíos | Explicar si faltan datos, no hay resultados para el filtro o la acción aún no es posible; sugerir el siguiente paso válido. |
| Métricas | Cuadrícula flexible con icono decorativo, etiqueta completa y valor con cifras tabulares. Permitir salto de línea sin puntos suspensivos. Diferenciar cero de dato no disponible. |
| Cuadrícula de estacionamientos | Espacio y fecha identificables, períodos legibles y leyenda textual de Disponible, Bloqueado, Reservado y Sin declarar; permitir consultar un intervalo en formato tabular legible. |
| Tablas y filtros | Cabeceras claras, filtros solo cuando ayuden a la tarea y opción de limpiarlos; conservar historial y columnas operativas necesarias. |

## Aplicación técnica y referencias

Primero configura el tema de Streamlit y compón controles nativos. Centraliza los tokens, layouts y patrones repetidos; no pegues estilos por vista. Usa HTML/CSS acotados a componentes propios solo si la API pública no resuelve la necesidad. Evita selectores internos (`data-testid`, clases generadas o cadenas de ancestros), inyecciones por widget y JavaScript para interacción o persistencia. No insertes datos de usuario en marcado sin escape.

La aplicación registra rutas con `st.navigation(position="hidden")` en cada ejecución y muestra los `st.page_link` de cliente en su cabecera. Gestión usa botones en `st.sidebar`. `st.grid` compone las zonas adaptables y el tema se elige en el menú nativo de Streamlit. Se mantienen Python 3.11+ y Streamlit 1.67+ sin dependencias nuevas. El botón primario oscuro nativo usa `#0F766E` con texto blanco; los enlaces oscuros conservan el turquesa.

`.streamlit/config.toml` define los temas y `src/ui_comun.py` reúne los componentes y estados semánticos. `src/producto.css` estiliza el marcado propio y contenedores con clave; usa SVG decorativos locales como máscaras para heredar el color. La excepción de integración oculta la barra lateral residual únicamente en el layout sin navegación lateral, porque el frontend puede recordar que estaba expandida. No se utiliza JavaScript ni se cambian estados persistidos.

| Referencia opcional | Utilidad y decisión |
|---|---|
| [Streamlit Facade](https://github.com/itsdaniyalm/streamlit-facade) | Inspiración para tokens y componentes temáticos. Su [manifiesto](https://raw.githubusercontent.com/itsdaniyalm/streamlit-facade/main/pyproject.toml) declara Python ≥3.8 y Streamlit ≥1.35, compatibles en papel con el rango local. No se probó en ejecución; su estrategia de CSS sobre widgets añade acoplamiento. No incorporarlo por defecto. |
| [Artículo del autor de Facade](https://medium.com/@itsdaniyalm/how-i-built-a-design-system-for-streamlit-in-pure-python-c304d0c8d9ec) | Útil para separar tokens de componentes. El ejemplo usa CSS inyectado sobre clases derivadas de claves y `!important`; no adoptar ese patrón como base ni inferir de él compatibilidad con todos los widgets. |
| [Guía de Deepnote](https://deepnote.com/blog/ultimate-guide-to-the-streamlit-library) | Referencia práctica para widgets, formularios y reruns. Aplicables sus ideas generales; verificar opciones concretas contra la documentación oficial de la versión soportada. No requiere integrar Deepnote. |
| [Tutorial de Towards Data Science](https://towardsdatascience.com/develop-an-interactive-ui-for-a-microservice-using-streamlit-5f8ef59edadd/) ([extracto del archivo consultado](https://medium.com/data-science/develop-an-interactive-ui-for-a-microservice-using-streamlit-5f8ef59edadd)) | Ilustra una capa de interfaz en Python sobre una lógica existente. Su enfoque de microservicio/Cloud Run no encaja con el alcance local; no se usa como guía de temas, sesiones ni arquitectura. |

Mantener la decisión nativa de las evaluaciones previas de [Ant Design](piloto_ux_cliente.md) y [shadcn-ui](evaluacion_ui_shadcn.md). Si un componente externo llega a ser imprescindible, probarlo de forma aislada en la versión mínima y en el entorno objetivo, con navegador real, teclado, ambos temas, formularios, reruns y estado, antes de añadirlo.
