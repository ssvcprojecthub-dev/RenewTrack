import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiRequest, type NotificationItem } from "@/api/workspace";
import { useDataset } from "@/features/items/api";

type NotificationList = {
  data: NotificationItem[];
  unread_count: number;
  meta: { page: number; page_size: number; total: number };
};

const EVERY_MINUTE = 60_000;

/** The user's notifications, newest first. */
export function useNotifications(page: number, pageSize: number, { live = false } = {}) {
  const dataset = useDataset();
  return useQuery({
    queryKey: ["notifications", dataset, page, pageSize],
    queryFn: async (): Promise<NotificationList> =>
      dataset
        ? { data: [], unread_count: 0, meta: { page, page_size: pageSize, total: 0 } }
        : apiRequest(`/api/v1/notifications?page=${page}&page_size=${pageSize}`),
    placeholderData: keepPreviousData,
    // Not while the tab is in the background; then as soon as the user is back.
    refetchInterval: live && EVERY_MINUTE,
    refetchOnWindowFocus: live,
  });
}

function useNotificationChange<Input>(send: (input: Input) => Promise<unknown>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: send,
    onSuccess: () => void client.invalidateQueries({ queryKey: ["notifications"] }),
  });
}

export const useMarkRead = () =>
  useNotificationChange((id: string) =>
    apiRequest(`/api/v1/notifications/${id}/read`, { method: "PATCH" }),
  );

export const useMarkAllRead = () =>
  useNotificationChange<void>(() =>
    apiRequest("/api/v1/notifications/read-all", { method: "POST" }),
  );
