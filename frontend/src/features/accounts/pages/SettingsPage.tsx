import Box from "@mui/material/Box";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import { useSearchParams } from "react-router";

import { KeyValueList, PageHeader, SectionCard } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { ChangePasswordForm } from "../components/ChangePasswordForm";
import { LlmAccountTab } from "../components/LlmAccountTab";
import { useCurrentUser } from "../session";

// The cards' width in the Figma screen.
const CARD_WIDTH = 720;
// By their name in the address, so another page can link to one.
const TABS = [
  { name: "profile", label: "Profile" },
  { name: "password", label: "Password" },
  { name: "llm-account", label: "LLM account" },
] as const;

function ProfileTab() {
  const profile = useCurrentUser();
  return (
    <SectionCard title="Profile" description="Only the admin can change your name, email or role.">
      <KeyValueList
        items={[
          { label: "Name", value: profile.full_name },
          { label: "Email", value: profile.email },
          { label: "Role", value: profile.role === "admin" ? "Admin" : "User" },
        ]}
      />
    </SectionCard>
  );
}

/** The user's own account: profile, password and LLM API keys. */
export function SettingsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = TABS.find(({ name }) => name === searchParams.get("tab"))?.name ?? "profile";

  return (
    <>
      <PageHeader
        title="Settings"
        description="Your account, your password and your own LLM API keys."
      />
      <Tabs value={tab} onChange={(_event, name: string) => setSearchParams({ tab: name })}>
        {TABS.map(({ name, label }) => (
          <Tab key={name} label={label} value={name} />
        ))}
      </Tabs>
      <Box
        sx={{
          // The LLM account has two columns of cards.
          width: tab === "llm-account" ? 2 * CARD_WIDTH : CARD_WIDTH,
          maxWidth: "100%",
          display: "flex",
          flexDirection: "column",
          gap: tokens.space.lg,
        }}
      >
        {tab === "profile" && <ProfileTab />}
        {tab === "password" && (
          <SectionCard title="Change password" description="You stay logged in on this device.">
            <ChangePasswordForm />
          </SectionCard>
        )}
        {tab === "llm-account" && <LlmAccountTab />}
      </Box>
    </>
  );
}
