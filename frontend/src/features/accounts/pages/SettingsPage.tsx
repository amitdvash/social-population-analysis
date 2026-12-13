import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Typography from "@mui/material/Typography";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import {
  Callout,
  FormDialog,
  KeyValueList,
  PageHeader,
  SectionCard,
  SelectField,
  TextInputField,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { getLlmAccount, removeLlmKey, saveLlmKey, type LlmAccount } from "../api";
import { ChangePasswordForm } from "../components/ChangePasswordForm";
import { useCurrentUser } from "../session";

// The cards' width in the Figma screen.
const CARD_WIDTH = 720;
const TABS = ["Profile", "Password", "LLM account"] as const;
type SettingsTab = (typeof TABS)[number];

function Actions({ children }: { children: React.ReactNode }) {
  return <Box sx={{ display: "flex", justifyContent: "flex-end" }}>{children}</Box>;
}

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

function LlmAccountTab() {
  const { load, retry } = useLoad(["llmAccount"], getLlmAccount);
  const queryClient = useQueryClient();
  const setAccount = (account: LlmAccount) => queryClient.setQueryData(["llmAccount"], account);
  const [apiKey, setApiKey] = useState("");
  const [isRemoving, setIsRemoving] = useState(false);

  return (
    <Loaded
      load={load}
      onRetry={retry}
      errorMessage="Your LLM account didn't load."
      loadingVariant="spinner"
    >
      {(shown) => {
        return (
          <>
            <SectionCard
              title="Personal LLM account"
              description="Connect your own OpenRouter account to run analyses with paid models, at your own token cost. Without it you can still use the free models."
            >
              <SelectField
                label="Provider"
                value={shown.provider}
                onChange={() => undefined}
                disabled
                options={[{ value: "openrouter", label: "OpenRouter" }]}
              />
              <TextInputField
                label="API key"
                type="password"
                autoComplete="off"
                placeholder={shown.masked_key ?? "sk-or-v1-…"}
                helperText="Stored encrypted. It is never shown again and never written to logs."
                value={apiKey}
                onChange={setApiKey}
              />
              {shown.masked_key && (
                <Callout tone="success">
                  Connected{shown.last_used ? ` · ${shown.last_used}` : ""}
                </Callout>
              )}
              <Actions>
                <Button
                  variant="contained"
                  disabled={apiKey.trim() === ""}
                  onClick={async () => {
                    setAccount(await saveLlmKey(apiKey.trim()));
                    setApiKey("");
                  }}
                >
                  Save
                </Button>
              </Actions>
            </SectionCard>
            {shown.masked_key && (
              <SectionCard title="Danger zone" danger>
                <Typography variant="body">
                  Removing the key stops paid runs that use your account. Runs that already finished
                  keep their results.
                </Typography>
                <Box>
                  <Button variant="contained" color="error" onClick={() => setIsRemoving(true)}>
                    Remove key
                  </Button>
                </Box>
              </SectionCard>
            )}
            <FormDialog
              open={isRemoving}
              title="Remove your API key?"
              description="Paid runs that use your account stop. You can add a key again at any time."
              confirmLabel="Remove key"
              destructive
              onConfirm={async () => {
                await removeLlmKey();
                setAccount({ ...shown, masked_key: null, last_used: null });
                setIsRemoving(false);
              }}
              onCancel={() => setIsRemoving(false)}
            />
          </>
        );
      }}
    </Loaded>
  );
}

/** The user's own account: profile, password and the API key for paid models. */
export function SettingsPage() {
  const [tab, setTab] = useState<SettingsTab>("Profile");

  return (
    <>
      <PageHeader
        title="Settings"
        description="Your account and your own access to paid LLM models."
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
