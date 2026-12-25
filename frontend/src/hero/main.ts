import { createHero } from './hero';

const canvas = document.querySelector('canvas')!;
const hero = await createHero(canvas);
const form = document.querySelector('form')!;
const input = form.querySelector('input')!;
const status = document.querySelector<HTMLElement>('.status')!;
form.addEventListener('submit', event => {
  event.preventDefault();
  hero.say(input.value);
  status.textContent = 'Words gathering';
});
document.querySelector('#lock')!.addEventListener('click', () => {
  hero.lock();
  status.textContent = 'Chain secured';
});
document.querySelector('#shred')!.addEventListener('click', () => {
  hero.shred();
  status.textContent = 'Words released';
});
document.querySelectorAll<HTMLButtonElement>('[data-mood]').forEach(button => {
  button.addEventListener('click', () => {
    const mood = button.dataset.mood as 'waiting' | 'hearing' | 'thinking' | 'speaking';
    hero.mood(mood);
    status.textContent = mood[0].toUpperCase() + mood.slice(1);
  });
});
document.querySelector('#refuse')!.addEventListener('click', () => {
  hero.refuse();
  status.textContent = 'Step refused';
});
const voice = document.querySelector<HTMLInputElement>('#voice')!;
voice.addEventListener('input', () => { hero.voice(Number(voice.value)); });
window.addEventListener('pagehide', event => { if (!event.persisted) hero.dispose(); });
