import { SignOutButton } from "./components/sign-out-button";

export default function Home() {
  return (
    <div className="flex flex-col flex-1 items-center justify-center bg-zinc-50 font-sans dark:bg-black">
      <h1>Jurix</h1>
      <SignOutButton />
    </div>
  );
}
