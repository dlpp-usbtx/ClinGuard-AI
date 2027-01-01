import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App.jsx";
import "./styles/main.css";
import "./styles/workspace.css";
import "./styles/login.css";
import "./styles/account-settings.css";
import "./styles/patient-picker.css";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
