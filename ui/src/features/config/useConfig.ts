import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useApi } from "../../api/context";
import type { NewRiskProfileForm, RiskProfileForm } from "../../api/types";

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
