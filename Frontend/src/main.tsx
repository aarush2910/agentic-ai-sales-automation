import { createRoot } from "react-dom/client";
import App from "./App";
import "./index.css";
document.documentElement.classList.toggle(
  "dark",
  localStorage.getItem("theme") === "dark",
);
createRoot(document.getElementById("root")!).render(<App />);
