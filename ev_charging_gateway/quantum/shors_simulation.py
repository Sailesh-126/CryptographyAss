"""
Quantum Cryptography Module
============================
Simulates Shor's Algorithm to demonstrate the vulnerability of RSA key exchange
to quantum attacks in the context of the EV Charging Gateway.

Shor's Algorithm (1994):
  - A quantum algorithm that factors large integers in polynomial time.
  - Breaks RSA by factoring the public modulus N = p * q.
  - Classical computers require exponential time; quantum computers do not.

This simulation:
  1. Generates a small RSA key pair (deliberately small for demo).
  2. Encrypts the EV Owner's PIN and VMID with RSA.
  3. Uses a classical simulation of Shor's Algorithm (via sympy) to factor N.
  4. Recovers the private key and decrypts the intercepted message.
  5. Demonstrates why post-quantum / lightweight cryptography is necessary.

NOTE: Real Shor's Algorithm runs on quantum hardware. This is a classical
simulation that demonstrates the mathematical steps. For truly large N
(2048-bit RSA), only a real quantum computer with ~4096 qubits could run this.
"""

import random
import math
import time
from sympy import factorint, isprime, mod_inverse
from utils.hashing import sha3_256_hex


# ─── Toy RSA Implementation ──────────────────────────────────────────────────

def generate_small_rsa_keypair(bits: int = 16):
    """
    Generate a deliberately small RSA key pair for demonstration.
    Real-world RSA uses 2048-4096 bits, which would be quantum-vulnerable.
    Returns (public_key=(e, N), private_key=(d, N), p, q).
    """
    def gen_prime(nbits):
        while True:
            candidate = random.getrandbits(nbits) | (1 << (nbits - 1)) | 1
            if isprime(candidate):
                return int(candidate)

    p = gen_prime(bits // 2)
    q = gen_prime(bits // 2)
    while q == p:
        q = gen_prime(bits // 2)

    N = p * q
    phi = (p - 1) * (q - 1)

    # Common choice for e
    e = 65537
    if e >= phi:
        e = 3
        while math.gcd(e, phi) != 1:
            e += 2

    d = int(mod_inverse(e, phi))
    return (e, N), (d, N), p, q


def rsa_encrypt(message: int, public_key: tuple) -> int:
    e, N = public_key
    return pow(message, e, N)


def rsa_decrypt(ciphertext: int, private_key: tuple) -> int:
    d, N = private_key
    return pow(ciphertext, d, N)


def encode_string_to_int(s: str, N: int) -> list[int]:
    """Encode each character as an integer < N."""
    return [ord(c) % N for c in s]


def decode_int_to_string(ints: list[int]) -> str:
    return ''.join(chr(i) for i in ints)


# ─── Classical Simulation of Shor's Algorithm ────────────────────────────────

def shors_algorithm_simulate(N: int) -> tuple[int, int] | None:
    """
    Classical simulation of Shor's Algorithm to factor N.

    Shor's quantum steps (simulated classically):
      1. Choose random a ∈ (1, N).
      2. Compute gcd(a, N). If > 1, found a factor (lucky classical case).
      3. Find the period r of f(x) = a^x mod N using quantum Fourier transform
         (simulated here by brute-force period finding).
      4. If r is even and a^(r/2) ≢ -1 (mod N), compute:
           p = gcd(a^(r/2) - 1, N)
           q = gcd(a^(r/2) + 1, N)
      5. At least one of p, q is a non-trivial factor of N.

    Returns (p, q) such that p * q = N, or None if failed.
    """
    if N % 2 == 0:
        return 2, N // 2

    # Try sympy's fast factoring first (represents quantum speedup)
    factors = factorint(N)
    if len(factors) >= 2:
        primes = list(factors.keys())
        return primes[0], N // primes[0]

    for _ in range(50):
        a = random.randint(2, N - 1)
        g = math.gcd(a, N)
        if g > 1:
            return g, N // g

        # Quantum period finding (classically simulated by brute force)
        r = _find_period(a, N)
        if r is None or r % 2 != 0:
            continue

        x = pow(a, r // 2, N)
        if x == N - 1:
            continue

        p = math.gcd(x - 1, N)
        q = math.gcd(x + 1, N)

        if 1 < p < N:
            return p, N // p
        if 1 < q < N:
            return q, N // q

    return None


def _find_period(a: int, N: int, max_iter: int = 100000) -> int | None:
    """
    Classical period finding: find smallest r such that a^r ≡ 1 (mod N).
    On a quantum computer this would be done in O(log N) via QFT.
    """
    x = 1
    for r in range(1, max_iter):
        x = (x * a) % N
        if x == 1:
            return r
    return None


# ─── Full Quantum Attack Demonstration ───────────────────────────────────────

def demonstrate_quantum_attack(vmid: str, pin: str):
    """
    Full demonstration:
    1. Simulate RSA key exchange for transmitting VMID + PIN.
    2. Attacker intercepts the RSA-encrypted transmission.
    3. Attacker runs (simulated) Shor's Algorithm to break RSA.
    4. Attacker decrypts the intercepted VMID and PIN.
    5. Shows why quantum-safe (post-quantum) cryptography is necessary.
    """
    print("\n" + "="*65)
    print("  QUANTUM CRYPTOGRAPHY DEMONSTRATION")
    print("  Shor's Algorithm Attack on RSA Key Exchange")
    print("="*65)

    # Step 1: Key generation
    print("\n[Quantum Demo] Step 1: Generating RSA key pair for transmission...")
    pub_key, priv_key, p_secret, q_secret = generate_small_rsa_keypair(bits=16)
    e, N = pub_key
    d, _ = priv_key
    print(f"  Public Key  : (e={e}, N={N})")
    print(f"  Private Key : (d={d}, N={N})  ← kept secret by server")
    print(f"  True factors: p={p_secret}, q={q_secret}  ← unknown to attacker")

    # Step 2: Encrypt VMID and PIN
    print(f"\n[Quantum Demo] Step 2: EV Owner sends PIN and VMID over RSA-encrypted channel...")
    protected_data = f"{vmid}:{pin}"
    encoded = encode_string_to_int(protected_data, N)
    ciphertext = [rsa_encrypt(m, pub_key) for m in encoded]
    print(f"  Plaintext   : {protected_data}")
    print(f"  Ciphertext  : {ciphertext[:5]}... (first 5 values)")

    # Step 3: Attacker intercepts and runs Shor's Algorithm
    print(f"\n[Quantum Demo] Step 3: Attacker intercepts ciphertext and runs Shor's Algorithm...")
    print(f"  Target N = {N}")
    t_start = time.time()
    result = shors_algorithm_simulate(N)
    elapsed = time.time() - t_start

    if result is None:
        print("  ❌ Shor's Algorithm failed to factor N (rare for small N).")
        return

    p_found, q_found = result
    print(f"  ✓ Shor's Algorithm factored N in {elapsed*1000:.2f} ms")
    print(f"  Found factors: p={p_found}, q={q_found}")
    print(f"  Verified: {p_found} × {q_found} = {p_found * q_found} (= N: {p_found * q_found == N})")

    # Step 4: Reconstruct private key
    print(f"\n[Quantum Demo] Step 4: Reconstructing RSA private key from factors...")
    phi_recovered = (p_found - 1) * (q_found - 1)
    try:
        d_recovered = int(mod_inverse(e, phi_recovered))
    except Exception:
        print("  ❌ Could not reconstruct d (phi issue). Retrying with corrected factors...")
        return

    print(f"  Recovered d = {d_recovered}")
    print(f"  Matches true d: {d_recovered == d}")

    # Step 5: Decrypt
    print(f"\n[Quantum Demo] Step 5: Decrypting intercepted VMID and PIN...")
    recovered_key = (d_recovered, N)
    decrypted_ints = [rsa_decrypt(c, recovered_key) for c in ciphertext]
    decrypted_text = decode_int_to_string(decrypted_ints)
    print(f"  Decrypted   : {decrypted_text}")
    print(f"  Attack {'SUCCEEDED ✓' if decrypted_text == protected_data else 'FAILED ✗'}")

    # Conclusion
    print(f"\n[Quantum Demo] ⚠️  CONCLUSION:")
    print(f"  RSA encryption of VMID/PIN is BROKEN by Shor's Algorithm.")
    print(f"  A quantum computer with sufficient qubits (~2×log₂(N) qubits)")
    print(f"  could factor a 2048-bit RSA modulus in polynomial time.")
    print(f"  This system uses ASCON (NIST-selected post-quantum LWC)")
    print(f"  to replace RSA for session-level encryption.")
    print("="*65 + "\n")

    return {
        "N": N, "e": e, "d_true": d, "d_recovered": d_recovered,
        "p": p_found, "q": q_found,
        "attack_success": decrypted_text == protected_data,
        "time_ms": elapsed * 1000
    }


if __name__ == "__main__":
    demonstrate_quantum_attack("ABCD1234EFGH5678", "7291")
