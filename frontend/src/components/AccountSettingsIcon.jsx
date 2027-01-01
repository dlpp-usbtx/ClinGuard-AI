const icons = import.meta.glob("../assets/account-settings/*.svg", {
  eager: true,
  query: "?url",
  import: "default",
});

export default function AccountSettingsIcon({ name }) {
  return <img className="account-settings-icon" alt="" src={icons[`../assets/account-settings/${name}.svg`]} />;
}
