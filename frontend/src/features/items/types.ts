import type { components, operations } from "@/api/schema";

export type Item = components["schemas"]["ItemOut"];
export type ItemStatus = components["schemas"]["ItemStatus"];
export type CycleType = components["schemas"]["CycleType"];
export type ItemPage = components["schemas"]["Page_ItemOut_"];
export type RenewBody = components["schemas"]["RenewRequest"];
export type ItemListQuery = NonNullable<
  operations["list_items_api_v1_items_get"]["parameters"]["query"]
>;
