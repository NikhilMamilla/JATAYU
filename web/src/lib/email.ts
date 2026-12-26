/** One plain address, the same rule as the server (`EMAIL` in api/schemas.py). */
const EMAIL = /^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(\.[A-Za-z0-9-]{1,63}){1,8}$/;
export const isEmail = (text: string): boolean => text.length <= 254 && EMAIL.test(text);
export const WRONG_EMAIL = "This is not an e-mail address. It looks like accounts@business.example.";
