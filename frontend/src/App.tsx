import { RouterProvider } from "react-router/dom";
import { useSession } from "@/hooks/useSession";
import { PinPage } from "@/pages/PinPage/PinPage";
import { router } from "./router";

export default function App() {
  const { status, markSignedIn } = useSession();

  // Blank for the moment it takes to ask, rather than flashing the PIN screen.
  if (status === "checking") return null;
  if (status === "signed_out") return <PinPage onSignedIn={markSignedIn} />;
  return <RouterProvider router={router} />;
}
