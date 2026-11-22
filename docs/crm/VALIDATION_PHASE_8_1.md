# Fase 8.1 — Validación integrada antes del piloto

Estado: pruebas técnicas terminadas; pendiente de aceptación del propietario.
Fecha: 2026-11-22. La fase 8.2 todavía no se ha iniciado.

## Alcance y aislamiento

Se verificaron los commits backend `c43a29d` y frontend `99900c8`, con dos cambios
de pruebas descritos abajo. El backend se ejecutó desde una copia limpia de Git
para excluir los cambios de Finanzas que ya estaban sin confirmar. No se incluyeron
exportaciones, contraseñas, bases de datos ni registros privados en el repositorio.

Las pruebas de permisos y escrituras usaron bases temporales de SQLite y PostgreSQL.
Sus usuarios/clientes de prueba desaparecen al destruir esas bases. No se crearon
cuentas, clientes, casos ni interacciones de demostración en la aplicación de trabajo.
Las comprobaciones de datos reales utilizaron la cuenta habitual del propietario,
sin modificar sus permisos, e impidieron ejecutar SQL de escritura.
No se abrió ni se inspeccionó la pantalla; la validación visual queda cubierta por
las aceptaciones anteriores y por el próximo recorrido real del propietario.

## Matriz verificada

| Área | Comportamiento autorizado | Límite verificado |
| --- | --- | --- |
| Clientes y perfiles | Consultar clientes dentro de los estudios/sedes permitidos y filtros seleccionados | Un estudio padre mostrado como navegación no concede acceso; perfiles e historiales fuera del ámbito se rechazan |
| Dinero y exportaciones | Ver importes y exportar cuando corresponden los permisos | Sin permiso de dinero se ocultan importes y se rechazan ordenaciones/exportaciones monetarias no autorizadas |
| Historial e interacción | Ver historial sin adquirir por ello el permiso para contactar | Las notas históricas mantienen el estudio de origen, incluso tras transferir un caso |
| Modo compartido | El personal elegible puede trabajar casos visibles del estudio | No se crean permisos de contacto, cierre o reapertura implícitos; los estudios siguen delimitados |
| Modo con asignación | Trabajar casos propios o autorizados de compañeros | Registrar por otro requiere su permiso y explicación; reprogramar por otro requiere además el permiso correspondiente |
| Creación y asignación | Crear deliberadamente y asignar a personal activo y elegible | Un caso activo por cliente/sede; rechazo de duplicados, usuarios inactivos y destinos fuera del ámbito |
| Mensaje pendiente | WhatsApp, email y SMS salientes pueden esperar respuesta sin otra fecha | Llamadas y contactos entrantes no admiten ese resultado; otro mensaje no completa el anterior |
| Registrar respuesta | Conservar el mensaje original y añadir resultado, autor y fecha de respuesta | Lectores no pueden escribir; respuestas duplicadas y pantallas obsoletas no sobrescriben información |
| Próxima interacción | Mantener fecha/hora por defecto o reprogramar con permiso | La respuesta y el plan se guardan juntos; errores no dejan una respuesta completada sin su plan |
| Compras y cierre | Revisar compras importadas y cerrar manualmente con evidencia o explicación | Un cambio de categoría, una compra comunicada o datos ausentes no cierran automáticamente el caso |
| No contactar | Aplicar la restricción de sede y suspender contactos salientes | Se respetan permisos separados de cierre/reapertura y privacidad de la explicación |
| Importaciones semanales | Actualizar asistencia, compras y evidencia manteniendo el seguimiento | Reimportar no duplica fuentes; un rollback no deja cambios parciales ni altera conversaciones |
| Concurrencia | Recuperar/reintentar una petición confirmada de forma idempotente | Carreras entre empleados, cierres, cambios de modo y guardados no duplican respuestas, casos o planes |
| Pantallas y compilación | Pruebas de lógica frontend y build de producción independiente | Sin alterar el servidor de desarrollo ni publicar el artefacto de build |

## Cambios de pruebas de esta fase

1. `crm/test_import_handover.py` añade dos pruebas integradas: crear mensajes
   pendientes, completar uno en otro turno con reprogramación, importar asistencia
   y compras, y comprobar que el caso, el mensaje pendiente, la respuesta y el plan
   se conservan. Incluye reimportación y una importación revertida.
2. `core_data/tests.py` reconoce explícitamente como retirada la antigua batería
   de planificación de rutinas cuando falta `RoutineSession`. Su importación de
   `Center` ya fallaba en `main`; ambos modelos dejaron de formar parte de Analytics.
   Se conserva el código histórico y se informa como un skip, sin eliminar ni
   desactivar pruebas actuales de Clientes, CRM, Analytics o Finanzas.

## Resultados

- Suite completa: 983 comprobaciones distribuidas en Core Data (89), Analytics
  (110), CRM (322) y Finanzas (462).
- SQLite: 983 comprobaciones, sin fallos; 23 skips (22 de PostgreSQL y la batería retirada).
- PostgreSQL local desechable: 983 comprobaciones sin fallos; un único skip
  corresponde a la batería retirada de planificación de rutinas.
- Frontend: 116 pruebas aprobadas.
- Build de producción frontend: aprobado en una copia independiente del servidor local.
- Lint completo: terminó sin errores; conserva 74 advertencias en pantallas existentes.
  Son principalmente dependencias de hooks y etiquetas `img`; no se hizo una limpieza
  general de esas pantallas dentro de esta fase.
- Coherencia de migraciones: `makemigrations --check --dry-run` sin cambios.
- Datos reales: 20 peticiones correctas sobre tres clientes y tres casos reales,
  usando la cuenta habitual, con SQL de escritura prohibido.
- Se compararon 16 tablas de usuarios/permisos/clientes/CRM con el respaldo local:
  todas permanecen idénticas tras la validación.

Los logs, la copia de código, el build, el respaldo y los detalles por cliente están
solo en el directorio privado `.local-crm`. No hubo cambios en producción, push,
merge a main ni ejecución de migraciones en la base de trabajo durante esta fase.

## Próximo ensayo propuesto por el propietario

Usar la cuenta habitual y clientes reales dentro de la copia local:

1. Elegir un estudio y varios clientes reales con situaciones diferentes.
2. Crear sus casos y registrar algunas interacciones: una respuesta recibida, un
   mensaje esperando respuesta y, si corresponde, una próxima interacción programada.
3. Antes de subir los informes, guardar el estado de esos casos: categoría actual,
   próximas fechas, mensajes pendientes e historial. El agente puede tomar esta
   lectura de referencia cuando el propietario indique los clientes elegidos.
4. Subir los informes nuevos de esa semana. Para comprobar renovaciones/compras,
   incluir el informe que contiene las compras; asistencia sola no acredita una compra.
5. Revisar que los datos nuevos aparecen, las notas y conversaciones permanecen,
   las próximas fechas se conservan y no hay duplicados. Los casos permanecen abiertos
   hasta decidir su cierre; una sugerencia de resolución no equivale a un cierre.

Ya se guardó un respaldo privado de la base local antes del piloto. Conviene tomar
además la lectura del paso 3 inmediatamente antes de la subida para poder comparar
exactamente las interacciones que el propietario acaba de registrar.

## Preparación local del piloto: retirada de demostraciones

El propietario autorizó eliminar todos los clientes/casos de demostración, incluidas
las pruebas manuales sobre clientes ficticios, conservando clientes reales e historial.
La limpieza se ensayó primero sobre otra copia y se aplicó después de un respaldo
nuevo y una pausa breve del backend local.

Resultado: 114 clientes de demostración, 109 casos y sus registros exclusivamente
vinculados fueron eliminados. Se eliminaron 18 cuentas QA; otras dos permanecen
inactivas para conservar referencias de autoría en casos reales y auditorías de
configuración. Sus tokens de acceso fueron revocados. Se conservaron los 18 casos
de clientes reales, sus conversaciones, los usuarios reales y la configuración.

Se compararon exactamente 832.887 filas conservadas con el respaldo; solo se
permitieron las dos desactivaciones QA autorizadas. Pasaron la comprobación de
claves foráneas y la integridad SQLite. Después, pasaron de nuevo 20 lecturas con
la cuenta habitual y tres clientes reales, más una petición HTTP al tablero con el
token existente del propietario. El backend local quedó reiniciado y operativo.

La base de trabajo continúa en SQLite; producción no se modificó. El script
excepcional, la lista cerrada de IDs, los resultados y los respaldos permanecen
privados en `.local-crm`. No se añadió una función de borrado al producto.
