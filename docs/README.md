# Documentación

- [Preferencias de entrenamiento](business/training-preferences.md): qué respetar al ajustar las rutinas.
- [Arquitectura](architecture/overview.md): datos, diagramas y decisiones que condicionan el proyecto.
- [Almacenamiento](architecture/data-storage.md): qué guarda la copia local en SQLite y qué queda en la nube.
- [Operación](operations/runbook.md): comandos y qué revisar cuando falta un entrenamiento.
- [Pendientes](backlog.md): siguientes pasos con un resultado comprobable.
- [Borrador de posibles agentes](draft.md): candidatos, alcance propuesto y decisiones abiertas antes de implementar.
- [Integración con Hevy](integrations/hevy.md) documenta las rutas públicas y las lecturas de Hevy Web.
- [API del Worker y del gimnasio](integrations/worker.md) describe las rutas, el acceso y los formatos.

## Criterio para documentar

Agregar contenido cuando ayude a usar, cambiar o diagnosticar algo. Mantener cada dato en un solo lugar, actualizar el archivo afectado y eliminar lo que dejó de aportar. El inicio está en el [README principal](../README.md) y el despliegue en [Cloudflare](../cloudflare/README.md).

Diagramas con fondo blanco, texto oscuro y SVG revisado. Secretos y entrenamientos completos permanecen fuera de la documentación.
