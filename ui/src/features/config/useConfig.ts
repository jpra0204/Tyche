import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useApi } from "../../api/context";
import type {
  BudgetsForm,
  StartingCashForm,
  NewRiskProfileForm,
  NewStrategyForm,
  RiskProfileForm,
  SaveView,
  StrategyForm,
} from "../../api/types";

export function useConfig() {
  const api = useApi();
  return useQuery({ queryKey: ["config"], queryFn: () => api.getConfig() });
}

// A save changes what every page shows: the config, the status, the profile lists.
export function useSaveRiskProfile() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ name, form }: { name: string | null; form: RiskProfileForm | NewRiskProfileForm }) =>
      name === null
        ? api.createRiskProfile(form as NewRiskProfileForm)
        : api.saveRiskProfile(name, form),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["config"] });
      void queryClient.invalidateQueries({ queryKey: ["status"] });
    },
  });
}

export function usePlugins() {
  const api = useApi();
  return useQuery({ queryKey: ["plugins"], queryFn: () => api.getPlugins() });
}

export function useSaveStrategy() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ name, form }: { name: string | null; form: StrategyForm | NewStrategyForm }) =>
      name === null ? api.createStrategy(form as NewStrategyForm) : api.saveStrategy(name, form),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["config"] });
      void queryClient.invalidateQueries({ queryKey: ["status"] });
      void queryClient.invalidateQueries({ queryKey: ["research"] });
    },
  });
}

function useConfigSave<F>(save: (form: F) => Promise<SaveView>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: save,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["config"] });
      void queryClient.invalidateQueries({ queryKey: ["status"] });
    },
  });
}

export function useSaveBudgets() {
  const api = useApi();
  return useConfigSave((form: BudgetsForm) => api.saveBudgets(form));
}

export function useSaveStartingCash() {
  const api = useApi();
  return useConfigSave((form: StartingCashForm) => api.saveStartingCash(form));
}
