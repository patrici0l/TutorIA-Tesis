export interface NavigationItem {
  path: string;
  label: string;
  description: string;
}
const common: NavigationItem[] = [
  { path: '/inicio', label: 'Inicio', description: 'Tu espacio de trabajo' },
];
const student: NavigationItem[] = [
  { path: '/materias', label: 'Mis materias', description: 'Consulta tus asignaturas y materiales habilitados' },
  { path: '/solicitar', label: 'Solicitar apoyo', description: 'Pide explicaciones, ejemplos o quizzes con tus materiales' },
  {
    path: '/actividades',
    label: 'Actividades asignadas',
    description: 'Ejercicios y materiales de tu profesor',
  },
  {
    path: '/practica',
    label: 'Práctica libre',
    description: 'Repaso voluntario con historial personal',
  },
  { path: '/historial', label: 'Historial', description: 'Resultados de práctica guardados' },
];
const teacher: NavigationItem[] = [
  { path: '/documentos', label: 'Mis documentos', description: 'Sube y prepara tus materiales de clase' },
  { path: '/recursos', label: 'Recursos', description: 'Crea recursos o retoma los que guardaste' },
  { path: '/paralelos', label: 'Mis paralelos', description: 'Organiza estudiantes por asignatura' },
  { path: '/actividades', label: 'Asignar y revisar actividades', description: 'Entrega recursos y consulta las respuestas' },
  { path: '/accesos', label: 'Acceso de estudiantes', description: 'Gestiona quién puede usar los materiales de cada asignatura' },
  { path: '/busqueda', label: 'Buscar fuentes', description: 'Consulta tus documentos preparados' },
  { path: '/perfiles', label: 'Perfiles y planificación de clase', description: 'Crea perfiles de aprendizaje y prepara actividades para G3 y G24' },
  { path: '/metricas', label: 'Uso de generación', description: 'Consulta solicitudes, tokens y tiempos de generación' },
];
export function navigationItems(role: string): NavigationItem[] {
  return [
    ...common,
    ...(role === 'student' ? student : role === 'teacher' || role === 'admin' ? teacher : []),
  ];
}
