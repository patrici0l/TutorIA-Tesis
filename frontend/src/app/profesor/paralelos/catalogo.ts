export interface Parallel {
  id: string;
  legacy: string | null;
  code: string;
  course: string;
  emails: string[];
}

export interface Catalog {
  groups: Parallel[];
  students: {email: string; nombre: string; apellido: string}[];
}

export const groupsUrl = '/api/v1/practice/assignments/groups';
