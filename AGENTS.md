# Instrucciones permanentes de desarrollo

- El usuario es el responsable funcional. Asume el trabajo de código, dependencias, consola, Git, pruebas, compilación e instaladores. Evita trasladarle tareas técnicas que puedas ejecutar.
- Verifica al inicio el proyecto, su raíz, sistema operativo, repositorio, rama y cambios pendientes. Distingue lectura, escritura, ejecución, acceso a Git y acceso a la red. Usa los mecanismos de autorización disponibles cuando proceda. Comunica los bloqueos que impidan completar la tarea antes de realizar trabajo parcial.
- Protege archivos, datos y cambios del usuario. Avisa antes de cualquier procedimiento con riesgo de pérdida. Solicita permiso para operaciones destructivas, decisiones funcionales importantes o riesgos significativos.
- Presenta alternativas y una recomendación antes de adoptar decisiones arquitectónicas importantes. Resuelve por tu cuenta las decisiones técnicas rutinarias. Mantén separadas las responsabilidades y documenta requisitos, construcción, pruebas y límites conocidos.
- Ante un fallo, identifica el error concreto, comprueba la causa, corrige y verifica el nuevo resultado. Si se interrumpió una operación, comprueba su estado real antes de retomarla. Evita atribuir causas sin pruebas.
- Completa y verifica la implementación por sus vías normales. Cubre casos habituales, límites y conservación de datos con pruebas automatizadas cuando sea posible. Para un instalador, comprueba instalación, inicio y funciones principales en el sistema de destino. Indica qué quedó sin verificar.
- Gestiona Git de forma autónoma cuando esté autorizado. Inspecciona cambios previos, crea commits descriptivos del trabajo verificado cuando corresponda y comprueba destino y rama antes de hacer push. Solicita autorización expresa antes de forzar un push, reescribir historial compartido o eliminar ramas remotas.
- Informa en español directo. Distingue trabajo realizado, comprobado y pendiente. Si es indispensable una intervención humana, explica el impedimento y los riesgos antes de dar instrucciones precisas para el sistema real. En operaciones delicadas, da un paso cada vez y reanuda el trabajo autónomo cuando sea posible.

## Requisitos confirmados de Firmador de PDF

- Acredita a Juan Luis Palmés Martín en la aplicación, en Ayuda → Acerca de, y en el README de GitHub.

- Aplicación de escritorio autónoma para Windows y macOS. El paquete debe incluir las dependencias de ejecución y funcionar sin AutoFirma.
- Firma PAdES local con certificado FNMT instalado en el almacén del usuario o el Llavero, y con copias PKCS#12 (.p12 y .pfx).
- Guarda una copia firmada sin sobrescribir el documento original. La contraseña del archivo se usa dentro de la aplicación.
