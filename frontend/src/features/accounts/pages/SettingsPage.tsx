import Box from "@mui/material/Box";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import { useState } from "react";

import { KeyValueList, PageHeader, SectionCard } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { ChangePasswordForm } from "../components/ChangePasswordForm";
import { LlmAccountTab } from "../components/LlmAccountTab";
import { useCurrentUser } from "../session";

// The cards' width in the Figma screen.
const CARD_WIDTH = 720;
const TABS = ["Profile", "Password", "LLM account"] as const;
type SettingsTab = (typeof TABS)[number];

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
  const [tab, setTab] = useState<SettingsTab>("Profile");

  return (
    <>
      <PageHeader
        title="Settings"
        description="Your account, your password and your own LLM API keys."
      />
      <Tabs value={tab} onChange={(_event, value: SettingsTab) => setTab(value)}>
        {TABS.map((label) => (
          <Tab key={label} label={label} value={label} />
        ))}
      </Tabs>
      <Box
        sx={{
          width: CARD_WIDTH,
          maxWidth: "100%",
          display: "flex",
          flexDirection: "column",
          gap: tokens.space.lg,
        }}
      >
        {tab === "Profile" && <ProfileTab />}
        {tab === "Password" && (
          <SectionCard title="Change password" description="You stay logged in on this device.">
            <ChangePasswordForm />
          </SectionCard>
        )}
        {tab === "LLM account" && <LlmAccountTab />}
      </Box>
    </>
  );
}
