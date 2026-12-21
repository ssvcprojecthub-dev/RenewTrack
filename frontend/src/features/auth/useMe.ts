import { useQuery } from "@tanstack/react-query";

import { useAuth } from "./AuthProvider";
import { devDataset } from "./devSession";
import { fetchMe } from "./fetchMe";

/** The signed-in user: name, organization, current role and assigned locations. */
export function useMe() {
  const { token, role } = useAuth();
  const dataset = devDataset(token);
  return useQuery({
    queryKey: ["me", dataset, dataset ? role : null],
    queryFn: () => fetchMe(dataset, role),
  });
}
