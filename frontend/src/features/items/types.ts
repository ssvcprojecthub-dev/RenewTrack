import type { components, operations } from "@/api/schema";

export type Item = components["schemas"]["ItemOut"];
export type ItemDetail = components["schemas"]["ItemDetailOut"];
export type ItemCycle = components["schemas"]["ItemCycleOut"];
export type ItemStatus = components["schemas"]["ItemStatus"];
export type ItemSort = components["schemas"]["ItemSort"];
export type CycleType = components["schemas"]["CycleType"];
export type ItemPage = components["schemas"]["Page_ItemOut_"];
export type RenewBody = components["schemas"]["RenewRequest"];
export type ItemListQuery = NonNullable<
  operations["list_items_api_v1_items_get"]["parameters"]["query"]
>;
export type StatusCountsMap = components["schemas"]["StatusCountsOut"];
export type DashboardSummary = components["schemas"]["DashboardSummaryOut"];
