import { useEffect, useMemo, useState } from 'react';
import { getFullPatientProfile } from '../patient/api';
import type { PatientApi, PatientProfile } from '../patient/types';
import type { ReceptionAppointmentsResult } from './types';

type Person = Pick<
  PatientProfile,
  'id' | 'fullName' | 'birthDate' | 'sex' | 'contactPhone'
>;
type Entry = { person: Person; expires: number };
const cacheMs = 60_000;
const concurrency = 4;
const maxCachedPatients = 21; // One desk page plus a direct appointment lookup.

// Patient has no batch read. Share a bounded queue between the table and the dialog.
export function useReceptionPatients(
  api: PatientApi | undefined,
  daily: ReceptionAppointmentsResult | undefined,
  dialogId: string | undefined,
) {
  const cache = useMemo(() => new Map<string, Entry>(), [api]);
  const [people, setPeople] = useState<Map<string, Person>>(new Map());
  const [failures, setFailures] = useState<Map<string, unknown>>(new Map());

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const ids = new Set<string>();
    if (dialogId) ids.add(dialogId);
    for (const item of daily?.items ?? []) {
      const id = item.appointment?.patientId;
      if (typeof id === 'string' && id) ids.add(id);
    }
    // Retain at most the previous page while the next request is in flight.
    const visible = new Map<string, Person>();
    for (const [id, entry] of cache) {
      if (entry.expires <= Date.now() || (daily && !ids.has(id)))
        cache.delete(id);
      else if (ids.has(id)) visible.set(id, entry.person);
    }
    setPeople(visible);
    setFailures(new Map());
    if (!api) return;

    const pending = [...ids].filter((id) => !visible.has(id));
    async function worker(patientApi: PatientApi) {
      while (!signal.aborted) {
        const id = pending.shift();
        if (!id) break;
        try {
          const { fullName, birthDate, sex, contactPhone } =
            await getFullPatientProfile(patientApi, id, signal);
          if (signal.aborted) return;
          const person = { id, fullName, birthDate, sex, contactPhone };
          cache.set(id, { person, expires: Date.now() + cacheMs });
          // Direct appointment lookups can also run without a daily list.
          if (cache.size > maxCachedPatients) {
            const oldest = cache.keys().next();
            if (!oldest.done) cache.delete(oldest.value);
          }
          setPeople((prev) => new Map(prev).set(id, person));
        } catch (error) {
          if (!signal.aborted)
            setFailures((prev) => new Map(prev).set(id, error));
        }
      }
    }
    const count = Math.min(concurrency, pending.length);
    for (let i = 0; i < count; i++) void worker(api);
    return () => controller.abort();
  }, [api, cache, daily, dialogId]);

  return { people, dialogError: dialogId ? failures.get(dialogId) : undefined };
}
