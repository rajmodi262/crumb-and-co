import { redirect } from "next/navigation";

/** The Ledger now lives inside the Kitchen page. */
export default function SpendRedirect() {
  redirect("/run");
}
