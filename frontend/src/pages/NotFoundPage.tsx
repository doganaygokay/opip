import { Link } from "react-router";
import { Page } from "../components/Page";
import { t } from "../i18n";

export function NotFoundPage() {
  return (
    <Page title={t("Page not found")} description={t("Nothing exists at this address.")}>
      <Link to="/" className="font-medium text-observed underline underline-offset-4">
        {t("Go to the overview")}
      </Link>
    </Page>
  );
}
