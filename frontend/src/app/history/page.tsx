import { redirect } from "next/navigation";

/** The Archive now lives inside the Kitchen page. */
export default function HistoryRedirect() {
  redirect("/run");
}
