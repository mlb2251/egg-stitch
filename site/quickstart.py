import estitch

result = estitch.compress(
    ["(f (* 2 a))", "(g (* b 2))", "(h (+ c c))", "(k (* 2 (+ d e)))"],
    rules=[
        "commute: (* ?x ?y) <=> (* ?y ?x)",
        "double: (* ?x 2) <=> (+ ?x ?x)",
    ],
    search="best-first",
    num_abstractions=1,
)
print(result["library"][0]["pattern"])
print("\n".join(result["rewritten_programs"]))
