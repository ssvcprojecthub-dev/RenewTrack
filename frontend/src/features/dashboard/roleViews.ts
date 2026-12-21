import type { Role } from "@/features/auth/AuthProvider";

type RoleView = {
  intro: string;
  /** Names the items the numbers cover. */
  scope: string;
  /** Count and list only the items this person is responsible for. */
  mine?: boolean;
  actionTitle: string;
  nothingToDo: string;
};

/** What each role's dashboard is about. Panels and quick actions follow from permissions. */
export const ROLE_VIEW: Record<Role, RoleView> = {
  owner: {
    intro: "Renewals and compliance across your organization.",
    scope: "All locations",
    actionTitle: "Needs action this week",
    nothingToDo: "Nothing needs action this week.",
  },
  admin: {
    intro: "Keep every location, person and renewal on track.",
    scope: "All locations",
    actionTitle: "Needs action this week",
    nothingToDo: "Nothing needs action this week.",
  },
  manager: {
    intro: "Renewals at the locations you manage.",
    scope: "Your locations",
    actionTitle: "Needs action at your locations",
    nothingToDo: "Nothing needs action at your locations this week.",
  },
  staff: {
    intro: "The renewals you're responsible for.",
    scope: "Your items",
    mine: true,
    actionTitle: "Your renewals to do",
    nothingToDo: "You have nothing to renew this week.",
  },
  viewer: {
    intro: "Read-only view of renewals at your locations.",
    scope: "Your locations",
    actionTitle: "Expired or expiring this week",
    nothingToDo: "Nothing expires this week.",
  },
};
