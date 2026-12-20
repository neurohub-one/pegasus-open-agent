import * as Switch from '@radix-ui/react-switch';

/** Interruptor acessível (Radix Switch) no lugar da caixa de seleção. */
export function Toggle(p: { id: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <Switch.Root id={p.id} className="toggle" checked={p.checked} onCheckedChange={p.onChange}>
      <Switch.Thumb className="toggle-thumb" />
    </Switch.Root>
  );
}
