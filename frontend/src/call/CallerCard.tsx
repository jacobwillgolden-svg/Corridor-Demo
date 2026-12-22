/** What the visitor needs for this call. Any name will do. He asks for both numbers, so they stay in sight until he has checked them. */
export function CallerCard({ small }: { small: boolean }) {
  return (
    <div className={`caller-card${small ? " small" : ""}`}>
      <p>
        {small ? "Any name is fine" : <><strong>Use any name you like.</strong> He'll also ask for these two numbers.</>}
      </p>
      <dl>
        <div>
          <dt>Customer ID</dt>
          <dd>CUST-1001</dd>
        </div>
        <div>
          <dt>Phone ends in</dt>
          <dd>4412</dd>
        </div>
      </dl>
    </div>
  );
}
