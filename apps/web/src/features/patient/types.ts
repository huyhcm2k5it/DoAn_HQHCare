export type PatientProfile = {
  id: string;
  version?: number;
  fullName: string;
  birthDate: string;
  relation: 'SELF' | 'OTHER';
  sex?: string;
  contactPhone?: string;
  address?: string;
  bhytSelfDeclared?: string;
  ownerUserId?: string;
  active?: boolean;
  createdAt?: string;
  updatedAt?: string;
};

// PT-004 returns only these four fields to a care-authorized reader.
export type PatientSummary = Pick<
  PatientProfile,
  'id' | 'fullName' | 'birthDate'
> & {
  sex: string | null;
  relation?: never;
};
export type PatientRead = PatientProfile | PatientSummary;

export type PatientPage = { items: PatientProfile[]; total: number };

export interface CreatePatientInput {
  relation: 'SELF' | 'OTHER';
  fullName: string;
  birthDate: string;
  sex?: string;
  contactPhone?: string;
  address?: string;
  bhytSelfDeclared?: string;
  ownerPhone?: string;
}

export interface UpdatePatientInput {
  fullName?: string;
  birthDate?: string;
  sex?: string | null;
  bhytSelfDeclared?: string;
  contactPhone?: string;
  address?: string;
  expectedVersion: number;
}

export interface PatientApiOptions {
  authorizationLease?: (action: string) => Promise<string>;
}

export interface PatientApi {
  searchForBilling?(
    name: string,
    page: number,
    signal?: AbortSignal,
  ): Promise<{
    items: Pick<PatientProfile, 'id' | 'fullName'>[];
    total: number;
  }>;
  search?(
    query: string,
    signal?: AbortSignal,
    options?: { page?: number; limit?: number },
  ): Promise<PatientPage>;
  list(page: number, limit: number, signal?: AbortSignal): Promise<PatientPage>;
  getById(patientId: string, signal?: AbortSignal): Promise<PatientRead>;
  create?(
    input: CreatePatientInput,
    signal?: AbortSignal,
  ): Promise<PatientProfile>;
  update?(
    patientId: string,
    input: UpdatePatientInput,
    signal?: AbortSignal,
  ): Promise<PatientProfile>;
}
