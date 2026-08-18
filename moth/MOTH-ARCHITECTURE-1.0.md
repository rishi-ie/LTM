# Moth Architecture 1.0

## A research-grade architecture for a conversational Semantic-LTM runtime

Document status: implemented-system architecture and research specification  
Architecture revision: moth-architecture/1.0  
Runtime name: Moth  
Parent research architecture: SEMANTIC-LTM-ARCH-1.2  
Equilibrium authority: unchanged Parasite v19  
Qualification status: implemented and locally tested; MOTH-Q1 blind qualification remains open

---

# Part I — How Moth works in simple words

Moth is a conversational reasoning system with three deliberately separated jobs.

First, it remembers evidence. When a user compiles a file or types a factual statement, Moth runs
the frozen BGE encoder once and stores every contextual token vector, together with the exact source
bytes and token locations. It does not compress those vectors into a sentence meaning, and it does
not store an answer, a relation graph, or a hidden interpretation.

Second, it reasons under an explicit dimension program. A dimension is a visible contract that says
which objects and predicates exist, which statements conflict, which requirements must be complete,
which conclusions are candidates, and how strongly each conclusion is supported. For example, the
software-review dimension defines tests, requirements, dependencies, violations, contradictions,
and the four possible decisions approve, request changes, reject, and unknown.

Third, it asks Parasite v19 to settle the grounded candidates. Moth converts the evidence and the
active dimension into signed atoms and factors. Parasite computes an equilibrium over all candidate
decisions. Moth independently checks the program and the equilibrium before allowing an answer.

In one line:

~~~text
user evidence
→ immutable token memory
→ explicit reasoning dimension
→ grounded atoms and signed factors
→ Parasite equilibrium
→ verified latent state
→ natural-language answer
~~~

The important boundaries are:

- The encoder writes evidence; it does not choose the answer.
- The dimension defines permitted reasoning; it does not mutate stored evidence.
- Parasite selects the most supported compatible state; the renderer does not reason.
- MiniMax may make the verified answer sound natural, but it cannot change the decision or add
  unauthorized claims.
- Assistant answers never become evidence.

Moth v1 is not an unrestricted language reasoner. Its current grounded-language boundary uses
registered, exact sentence constructions and explicit repeated object names. The stored BGE vectors
are genuine uncompressed contextual token evidence, but the implemented v1 grounder does not yet
infer arbitrary predicates from vector geometry. That distinction is part of the architecture, not
hidden in a footnote.

---

# Part II — Research thesis and scope

## 1. Thesis

Moth instantiates the bounded Semantic-LTM thesis as an operational terminal runtime:

\[
\mathcal{S}
\xrightarrow{\mathcal{E}_{\theta}}
\mathcal{F}
\xrightarrow{\mathcal{D},q}
\mathcal{P}
\xrightarrow{\mathcal{L}}
(\Phi,R)
\xrightarrow{\operatorname{BEA}_{v19}}
x^\star
\xrightarrow{\mathcal{V},\mathcal{A},\mathcal{R}}
y.
\]

Here:

- \(\mathcal{S}\) is the set of persistent sources and live user statements.
- \(\mathcal{E}_{\theta}\) is the frozen BGE compilation encoder.
- \(\mathcal{F}\) is an immutable topology-neutral contextual-token field.
- \(\mathcal{D}\) is a set of active reasoning-dimension contracts.
- \(q\) is the bounded question.
- \(\mathcal{P}\) is the grounded request program.
- \(\mathcal{L}\) lowers the program into BEA atoms \(\Phi\) and factors \(R\).
- \(x^\star\) is the verified equilibrium or latent state.
- \(\mathcal{V}\) is structural and equilibrium verification.
- \(\mathcal{A}\) is authorization.
- \(\mathcal{R}\) is deterministic or contained provider rendering.
- \(y\) is the user-visible response.

The architectural claim is separation of persistent evidence from runtime interpretation:

\[
\mathcal{F}(\mathcal{S}) \perp \mathcal{D},q,\mathcal{P},x^\star,y.
\]

The field is compiled without knowing the future question or dimension. A later request activates a
dimension over a pinned field generation and creates an ephemeral grounded topology.

## 2. Implemented bounded claim

The implemented runtime supports:

- strict UTF-8 files and direct text compilation;
- immutable persistent generations and live session overlays;
- uncompressed normalized final-layer BGE token rows;
- exact explicit object identity through canonical surface serials;
- registered question and predicate constructions;
- generic incompatibility closure;
- bounded obligation aggregation;
- categorical software-review decisions;
- unchanged Parasite v19 solve and verify;
- structural Moth verification;
- deterministic decoding;
- output-only MiniMax rendering with containment;
- provider-free replay.

## 3. Explicit non-claims

Moth Architecture 1.0 does not claim:

- unrestricted natural-language understanding;
- pronoun, alias, implicit, pragmatic, temporal, or commonsense resolution;
- arbitrary dimensions written as informal prompts;
- discovery of new predicates or ontologies;
- vector-geometric predicate induction in the current grounder;
- hidden chain-of-thought extraction or simulation;
- unrestricted theorem proving;
- global optimality outside the bounded BEA program;
- production security, scale, availability, or safety certification;
- completion of MOTH-Q1.

## 4. Relationship to Semantic-LTM Architecture 1.2

Moth retains the parent architecture's central laws:

1. compile source evidence once;
2. preserve contextual token rows as persistent authority;
3. keep the field immutable and topology-neutral;
4. supply runtime dimensions separately;
5. lower all eligible candidates into a signed program;
6. use unchanged Parasite v19 as equilibrium authority;
7. independently verify before authorization;
8. decode only authorized claims;
9. replay without the encoder or external renderer.

Moth specializes those laws into a usable conversation and workspace protocol. It does not replace
or retroactively modify SEMANTIC-LTM-ARCH-1.2.

---

# Part III — System boundaries and invariants

## 5. Trust and authority boundaries

Moth divides the system into six authority zones.

### 5.1 Source authority

Only exact user or file bytes placed into a source or session generation carry evidence authority.
Questions are request material, not facts. Assistant and renderer text have authority zero.

### 5.2 Encoder authority

The frozen encoder is authorized only to create contextual token evidence during compilation. It
cannot be called while answering a request.

### 5.3 Dimension authority

A dimension contract authorizes predicate vocabulary, constructions, incompatibilities, rules,
aggregates, priorities, and decision families. It cannot rewrite source bytes or token rows.

### 5.4 Grounding authority

The grounder may instantiate only constructions declared by the active dimension. It may not invent
an undeclared predicate or repair an unsupported sentence through world knowledge.

### 5.5 Equilibrium authority

Parasite v19 solve is the only component that selects the equilibrium state. Parasite v19 verify is
the authority for the equilibrium certificate.

### 5.6 Rendering authority

A renderer may express only the selected decision, authorized claim identifiers, evidence
identifiers, and public factor lineage. It cannot change the latent state.

## 6. Architectural invariants

For every published field generation \(G\), request \(Q\), program \(P\), certificate \(C\),
authorization \(A\), and result \(Y\), the following must hold.

### I1 — Evidence immutability

\[
\operatorname{published}(G)
\Rightarrow
\forall t'>t_G,\quad \operatorname{bytes}(G,t')=\operatorname{bytes}(G,t_G).
\]

### I2 — Topology neutrality

\[
\operatorname{content}(G)
\cap
\{\text{predicates, rules, decisions, factors, answers}\}
=\varnothing.
\]

### I3 — Request-time encoder prohibition

\[
N_{\text{encoder}}^{\text{request}}=0.
\]

### I4 — Exhaustive registered grounding

Within resource bounds, every construction, compatible parameter ordering, incompatibility, and
decision candidate authorized by the active program is audited.

### I5 — No pre-BEA decision selection

\[
\operatorname{selectedDecision}(P)=\varnothing
\quad\text{before}\quad
\operatorname{solve}_{v19}(P).
\]

### I6 — Dual verification

\[
\operatorname{authorize}
\iff
V_{\text{Moth}}(G,Q,P)
\land
V_{v19}(\Phi,R,x^\star).
\]

### I7 — Claim containment

\[
\operatorname{claims}(Y)\subseteq \operatorname{claims}(A),
\qquad
\operatorname{evidence}(Y)=\operatorname{evidence}(A).
\]

### I8 — Assistant non-authority

\[
a_{\text{assistant}}=a_{\text{renderer}}=a_{\text{question}}=0.
\]

### I9 — Content-derived identity

Every immutable object is addressed by a domain-separated hash over canonical content.

### I10 — Provider-free replay

The semantic result can be reproduced without BGE or MiniMax from the sealed field, program, BEA
artifacts, certificate, and authorization.

---

# Part IV — Immutable contextual-token field

## 7. Encoder root

The reference Moth v1 root uses:

~~~text
model: BAAI/bge-large-en-v1.5
revision: d4532f2586b716fbde44bc9fb1c5f4e4e0f590cb
hidden size: 1024
layers: 24
attention heads: 16
mode: evaluation
dropout: disabled
gradients: disabled
request-time calls: forbidden
~~~

The concrete root pins the model, tokenizer, configuration, numeric profile, and Parasite v19
identities. A model path alone is not an identity.

## 8. Source model

A source envelope contains:

\[
S=(id,\;b,\;tier,\;scope,\;group,\;reality,\;validity,\;metadata),
\]

where \(b\) is the exact strict UTF-8 byte string.

The source authority map is:

\[
a(S)=
\begin{cases}
1.00 & \text{primary persistent},\\
1.00 & \text{weight persistent},\\
0.90 & \text{secondary persistent},\\
0.80 & \text{live user session},\\
0 & \text{question, assistant, or renderer}.
\end{cases}
\]

Independent-source keys are preserved so duplicate evidence from one origin cannot masquerade as
multiple independent observations.

## 9. Sentence segmentation and offsets

Segmentation is deterministic and preserves:

- source ID;
- sentence ID;
- Unicode character start and end;
- UTF-8 byte start and end;
- exact sentence bytes;
- executability status.

For a sentence span \([c_0,c_1)\), byte offsets are:

\[
b_0=\left|\operatorname{UTF8}(s[0:c_0])\right|,
\qquad
b_1=\left|\operatorname{UTF8}(s[0:c_1])\right|.
\]

The substring invariant is:

\[
\operatorname{UTF8}(s[c_0:c_1])=\operatorname{sourceBytes}[b_0:b_1].
\]

## 10. Tokenization and windows

Sentences are tokenized without semantic truncation. Let the content token sequence be:

\[
T=(t_0,t_1,\ldots,t_{n-1}).
\]

The implementation uses:

~~~text
model window: 256 including CLS and SEP
content window: 254
stride: 192
concrete content overlap: 62
~~~

The concrete overlap is \(254-192=62\). The commonly stated nominal overlap of 64 includes the
two special-token positions and must not be used as the content-row law.

Window \(w\) begins at \(s_w=192w\) and contains:

\[
W_w=[\mathrm{CLS},t_{s_w},\ldots,t_{\min(s_w+254,n)-1},\mathrm{SEP}].
\]

## 11. Deterministic overlap ownership

If token \(t_j\) occurs in multiple windows, its owner is:

\[
w^\star(j)=
\arg\min_{w:j\in W_w}
\left(
\left|\ell_{jw}-c_w\right|,
\;w
\right),
\]

where \(\ell_{jw}\) is the token's local content position and \(c_w\) is the content-window center.
The second term gives the lower window index deterministic tie priority.

Only the final contextual row from \(w^\star(j)\) is persistent authority.

## 12. Numeric law

For the selected final contextual token state \(h_j\in\mathbb{R}^{1024}\):

\[
\tilde h_j=
\frac{\operatorname{float64}(h_j)}
{\left\|\operatorname{float64}(h_j)\right\|_2}.
\]

Compilation rejects nonfinite values and norms smaller than \(10^{-12}\). The vector is then cast
once:

\[
v_j=\operatorname{LEFloat32}(\tilde h_j).
\]

There is no repeated float32 accumulation, sentence-level semantic compression, or persisted
attention matrix.

## 13. Token anchor contract

Each persistent token anchor records:

~~~text
token-anchor ID
token ID
source ID
sentence ID
character span
UTF-8 byte span
absolute content-token position
owner-window index
owner-window position
overlap status
vector-row index
containing vector-blob hash through the compiled-source artifact
~~~

The field may also retain sentence anchors and optional administrative metadata, but sentence
vectors are not semantic authority.

## 14. Executable and opaque sentences

The default executable bound is 32 content WordPieces. A longer sentence may remain in the field as
opaque contextual evidence, but it cannot instantiate v1 predicate constructions.

\[
\operatorname{executable}(s)
\iff
|T_s|\le 32.
\]

This prevents silent truncation while keeping runtime grounding bounded.

## 15. Atomic compilation

Publication follows:

~~~text
exclusive workspace lock
→ temporary sibling artifact
→ write
→ flush
→ fsync file
→ verify content hash
→ atomic rename
→ fsync parent
→ active pointer update last
~~~

If a process stops before the final pointer update, the previous generation remains authoritative.

---

# Part V — Persistent memory and live conversation

## 16. Persistent generations

Let \(P_n\) be the \(n\)-th persistent generation. It contains references to immutable source and
compiled artifacts, plus tombstones for retracted sources:

\[
P_{n+1}=
\operatorname{publish}
\left(
(P_n\cup\{S_{\text{new}}\})\setminus R
\right).
\]

Retraction does not delete history. It publishes a successor generation in which the source is no
longer active.

## 17. Session overlays

Let \(O_t\) be the active user-evidence overlay after turn \(t\). The effective field is:

\[
G_t=P_n\oplus O_t.
\]

The operator \(\oplus\) is a pinned immutable composition, not an in-place merge.

For a turn containing declarations \(d_t\) and an optional question \(q_t\):

\[
O_t=\operatorname{publish}(O_{t-1}\cup\operatorname{compile}(d_t)),
\]

\[
\operatorname{answer}(q_t)
=
\operatorname{run}(P_n\oplus O_t,q_t,\mathcal{D}_t).
\]

Therefore a factual statement and question in the same turn use the newly published statement.

## 18. Conversation authority rules

The live protocol is:

1. parse slash commands before evidence compilation;
2. ignore registered social-only phrases;
3. segment user input;
4. permit at most one executable question per turn;
5. compile declarative user sentences;
6. retain unsupported declarations as opaque session evidence;
7. publish a new overlay;
8. execute the question over the pinned effective generation;
9. store assistant output only in non-authoritative UI history.

Questions never become facts. MiniMax output never becomes facts.

## 19. Promotion, forgetting, and retraction

Promotion creates a persistent source that references the original user bytes:

\[
\operatorname{promote}(turn)
\rightarrow P_{n+1}.
\]

Forgetting publishes a new session overlay excluding a turn:

\[
O_{t+1}=O_t\setminus\{turn_i\}.
\]

Historical generations remain addressable and replayable. Retraction similarly changes active
persistent membership without erasing archived bytes.

---

# Part VI — Dimension programs

## 20. Dimension as executable reasoning contract

A Moth dimension is not a persona prompt and not prose chain of thought. It is an immutable typed
program:

\[
\mathcal{D}
=
(\Theta,\Pi,\mathcal{C},\mathcal{Q},\mathcal{R},
\mathcal{I},\mathcal{G},\mathcal{W},\Delta,\Lambda),
\]

where:

- \(\Theta\) is the parameter and object-type schema;
- \(\Pi\) is the predicate registry;
- \(\mathcal{C}\) is the registered sentence-construction set;
- \(\mathcal{Q}\) is the question-construction set;
- \(\mathcal{R}\) is the rule set;
- \(\mathcal{I}\) is the incompatibility registry;
- \(\mathcal{G}\) is the aggregate registry;
- \(\mathcal{W}\) contains priority and decision weights;
- \(\Delta\) is the categorical decision family;
- \(\Lambda\) is the resource-bound contract.

## 21. Program validation

A dimension is rejected before publication if:

- its revision or content hash is invalid;
- a parameter type is undeclared;
- a construction references an undeclared parameter;
- a rule conclusion contains an unbound variable;
- a rule has more than eight premises;
- the rule graph is cyclic;
- maximum program depth exceeds eight;
- incompatible predicates have incompatible signatures;
- any weight is nonfinite or outside \([0,1]\);
- required categorical weights are separated by less than the registered alternative margin;
- the estimated ground program can exceed Moth limits;
- a question targets an undeclared decision family.

## 22. Bundled software-review vocabulary

The bundled software-review dimension registers:

~~~text
proposes(Change)
requires(Requirement, Change)
satisfies(Change, Requirement)
unsatisfied(Change, Requirement)
tests(Test, Change)
passes(Test)
fails(Test)
missing(Test)
depends_on(Change, Dependency)
available(Dependency)
unavailable(Dependency)
violates(Change, Invariant)
decision(Change, approve)
decision(Change, request_changes)
decision(Change, reject)
decision(Change, unknown)
~~~

The current implementation accepts only frozen full-sentence constructions for these predicates.
New object names are allowed; new predicate meanings are not.

## 23. Question contracts

The software-review target is grounded through registered constructions equivalent to:

~~~text
Should we approve Change?
Can Change be approved?
What is the review decision for Change?
~~~

The question supplies the target object surface, not a pre-bound object ID. Ambiguous or unsupported
question forms produce bounded abstention or clarification.

---

# Part VII — Identity and predicate grounding

## 24. Identity serial

For an explicit mention \(m\), canonical text is:

\[
n(m)=
\operatorname{strip}
\left(
\operatorname{collapseWS}
\left(
\operatorname{casefold}
\left(
\operatorname{NFC}(m)
\right)
\right)
\right).
\]

Its identity serial is:

\[
\iota(m)
=
H_{\text{moth/identity-serial/1}}
\left(
\operatorname{UTF8}(n(m))
\right).
\]

Exact canonical-name equality gives identity continuity:

\[
m_a\equiv m_b
\iff
\iota(m_a)=\iota(m_b).
\]

Moth v1 deliberately does not equate aliases or pronouns.

## 25. Exact-construction grounding

For each executable sentence \(s\) and active predicate construction \(c\), Moth matches the full
sentence and enumerates compatible parameter captures:

\[
\mathcal{H}(s)
=
\bigcup_{c\in\mathcal{C}}
\operatorname{FullMatch}(c,s).
\]

An accepted hypothesis is:

\[
h=
(predicate,\;orderedSerials,\;polarity,\;sourceSpan,\;confidence).
\]

Current registered matches use grounding confidence:

\[
c_{\text{ground}}(h)=1.0.
\]

Competing, rejected, opaque, and unsupported hypotheses remain auditable with rejection reasons.

## 26. Honest role of BGE in Moth v1

The BGE encoder supplies contextual token rows and exact vector provenance. The implemented
ground_program path does not use cosine similarity, learned relation heads, token attention, or
latent vector distances to accept predicates.

Formally, in v1:

\[
\frac{\partial\,\operatorname{Ground}(s,\mathcal{D})}
{\partial\,v_j}=0
\]

for accepted registered predicate identity, while \(v_j\) remains part of the sealed field
authority and future-compatible evidence representation.

This is a major boundary. Moth v1 validates the immutable token-memory, program-grounding, BEA,
verification, and conversation pipeline. It does not validate arbitrary natural-language grounding
from embeddings.

## 27. Unsupported constructions

If an executable target-relevant sentence does not match any registered construction, Moth records:

- the exact sentence span;
- the active dimension;
- the rejected hypotheses;
- an unsupported reason;
- unknown support for the target when applicability is established.

It does not select the nearest registered sentence.

---

# Part VIII — Generic contradiction closure and obligations

## 28. Incompatibility relation

For each declared incompatibility:

\[
P(\mathbf{x})\;\bot\;Q(\mathbf{x}),
\]

Moth generates generic closure rather than predicate-specific answer code.

If both grounded atoms exist:

\[
P(\mathbf{x})\land Q(\mathbf{x})
\rightarrow
\operatorname{unresolvedConflict}(P,Q,\mathbf{x}),
\]

\[
\operatorname{unresolvedConflict}(P,Q,\mathbf{x})
\rightarrow
\operatorname{conflictLock}(target),
\]

\[
\operatorname{conflictLock}(target)
\rightarrow
\operatorname{decision}(target,unknown).
\]

The bundled incompatibilities include:

\[
passes(T)\bot fails(T),
\]

\[
satisfies(C,R)\bot unsatisfied(C,R),
\]

\[
available(D)\bot unavailable(D).
\]

## 29. Target connectivity

A conflict is connected to target \(C\) when:

1. \(C\) occurs directly in the incompatible predicate arguments; or
2. an explicit grounded relation shares the conflicting object with a predicate containing \(C\).

This blocks unrelated conflicts from forcing the target decision to unknown.

## 30. Intermediate opposition

Conflict opposition targets intermediate eligibility atoms, not negative categorical decisions:

\[
\operatorname{conflictLock}(C)
\dashv
\operatorname{eligibleForApproval}(C).
\]

Categorical decisions are always represented as positive candidate atoms. Moth forbids lowering
negative-polarity decision atoms because they can appear as false answer alternatives.

## 31. Explicit-obligation aggregates

Define explicit obligation sets:

\[
\operatorname{Req}(C)=\{R:requires(R,C)\},
\]

\[
\operatorname{Test}(C)=\{T:tests(T,C)\},
\]

\[
\operatorname{Dep}(C)=\{D:dependsOn(C,D)\}.
\]

Their completion predicates are:

\[
\operatorname{AllReq}(C)
\iff
\operatorname{Req}(C)\ne\varnothing
\land
\forall R\in\operatorname{Req}(C),\;satisfies(C,R),
\]

\[
\operatorname{AllTests}(C)
\iff
\operatorname{Test}(C)\ne\varnothing
\land
\forall T\in\operatorname{Test}(C),\;passes(T),
\]

\[
\operatorname{AllDeps}(C)
\iff
\forall D\in\operatorname{Dep}(C),\;available(D).
\]

Approval readiness is:

\[
\operatorname{ApprovalReady}(C)
\iff
\operatorname{AllReq}(C)
\land
\operatorname{AllTests}(C)
\land
\operatorname{AllDeps}(C)
\land
\neg\operatorname{ConflictLock}(C)
\land
\neg\exists I\,violates(C,I).
\]

Closed-world reasoning is permitted only inside these explicitly declared obligation sets. Absence
of an arbitrary fact does not imply its negation.

## 32. Repair and rejection conditions

Repair support is generated by:

\[
\exists R\in Req(C):unsatisfied(C,R),
\]

\[
\exists T\in Test(C):fails(T)\lor missing(T),
\]

\[
\exists D\in Dep(C):unavailable(D).
\]

Rejection support is generated by:

\[
\exists I:\;violates(C,I).
\]

The v1 implementation treats every registered violation of the target as rejection support; it
does not require a separate critical predicate.

## 33. Unknown conditions

Unknown receives support when:

- an unresolved connected conflict exists;
- the target is unregistered or ambiguously bound;
- a required explicit obligation lacks decisive status;
- an applicable executable sentence is unsupported;
- resource limits are exceeded;
- structural or equilibrium verification disagrees.

---

# Part IX — Decision candidates and priority semantics

## 34. Complete categorical candidate set

For every review target \(C\), Moth creates:

\[
\Delta_C=
\{
d_{approve},
d_{request},
d_{reject},
d_{unknown}
\}.
\]

All four atoms exist even when some receive no positive factors:

\[
d_z=\operatorname{decision}(C,z),
\quad
z\in
\{approve,requestChanges,reject,unknown\}.
\]

Candidate existence is not candidate support.

## 35. Frozen bundled weights

The bundled software-review decision support weights are:

| Grounded condition | Candidate | Base weight |
|---|---|---:|
| unresolved conflict | unknown | 1.00 |
| target violation | reject | 0.90 |
| required repair | request changes | 0.75 |
| complete positive obligations | approve | 0.60 |
| insufficient evidence | unknown | 0.90 |

These weights are visible, immutable per request, and separated by more than the v19 alternative
margin of \(0.05\).

## 36. Current priority implementation

The ground program creates support in this order:

1. unsupported applicability supports unknown;
2. connected conflict supports unknown;
3. target violation supports reject unless the target itself is unsupported;
4. repair supports request changes only when reject and unknown are not already supported;
5. complete positive evidence supports approve only when no higher-priority support exists;
6. otherwise incomplete evidence supports unknown.

This deterministic support construction encodes the dimension's declared priority policy. It does
not directly select the final BEA state.

## 37. Grounding versus equilibrium

Moth performs deterministic symbolic grounding before equilibrium. Therefore:

- grounding decides which registered factors are legally emitted;
- the dimension priority policy determines factor weights;
- Parasite v19 selects among the emitted categorical candidates.

The implementation is not a joint optimizer over arbitrary token interpretations and decisions.
This distinction prevents the architecture document from overstating the role of the optimizer.

---

# Part X — BEA lowering and mathematical equilibrium

## 38. BEA field construction

Moth lowers content-derived objects into the unchanged Parasite contracts:

~~~text
FieldAtom
FieldFactor
provenance/source-group records
FieldGeneration
RequestProgram
~~~

Ground facts become assertion factors. Dimension rules and generic closures become implication
factors. Categorical supports become positive assertion factors over decision atoms.

## 39. Effective factor weight

For a factor \(f\):

\[
w_f=
\min
\left(
1,\;
a_f c_f b_f
\right),
\]

where:

- \(a_f\) is source authority;
- \(c_f\) is grounding confidence;
- \(b_f\) is the dimension base weight, including priority.

For a decision-support factor, Moth uses an empty-premise positive assertion with authority and
confidence \(1\), and the declared categorical support in \(b_f\). Evidence IDs remain in the
factor identity and public lineage.

This avoids unintentionally multiplying a session authority of \(0.8\) by approval weight \(0.6\)
to obtain \(0.48\), which would fall below the v19 activation threshold.

## 40. Source-group normalization

Duplicate evidence within one independent-source group uses maximum support:

\[
s_g(a)=\max_{f\in g}s_f(a).
\]

Independent groups combine through noisy OR:

\[
s(a)
=
1-\prod_g(1-s_g(a)).
\]

The same grouping principle is applied to opposing support. Repeating one source therefore cannot
manufacture independence.

## 41. State variables

For each atom \(a\), let:

\[
x_a^+\in[0,1]
\]

denote positive activation and:

\[
x_a^-\in[0,1]
\]

denote opposing activation.

Factors induce target values \(t_f^+\) and \(t_f^-\). Parasite v19 minimizes its registered
weighted residual objective. Abstractly:

\[
J(x)
=
\sum_{f\in R}
w_f
\left[
(x_{\operatorname{out}(f)}^+-t_f^+(x))^2
+
(x_{\operatorname{out}(f)}^--t_f^-(x))^2
\right].
\]

The exact transition, sweep order, residual, objective, source normalization, and disposition laws
are those of the imported Parasite v19 implementation. Moth does not copy or alter them.

## 42. Implication factors

For an all-implies factor with premises \(p_1,\ldots,p_k\), premise satisfaction is bounded by the
registered conjunction law. Conceptually:

\[
u_f(x)=\min_{j=1}^k x_{p_j}^+.
\]

The consequent receives weighted support derived from \(u_f\). Signed incompatibility factors
increase opposing activation on an intermediate atom.

## 43. Equilibrium

Starting from the v19 initial state \(x^{(0)}\), solve computes:

\[
x^{(t+1)}=T_{v19}(x^{(t)};\Phi,R,\rho),
\]

up to the registered maximum of 64 sweeps, stopping only under the v19 convergence law.

The proposed equilibrium is:

\[
x^\star=x^{(t^\star)}.
\]

The verifier reconstructs the full state, objective, residual, trajectory, disposition, and
counterfactual evidence-removal behavior required by v19.

## 44. Decision interpretation

The default v19 constants used by the Moth request boundary include:

~~~text
activation threshold: 0.50
tension threshold: 0.50
alternative margin: 0.05
residual tolerance: 1e-8
objective tolerance: 1e-10
maximum sweeps: 64
~~~

A decision is authorized only if the categorical state satisfies the v19 disposition and Moth's
candidate-coverage rules. Exact alternatives and tension remain visible rather than silently
discarded.

## 45. Resource bounds

The default Moth root enforces:

~~~text
scoped sources: at most 8
executable sentences: at most 64
content WordPieces per executable sentence: at most 32
active dimensions: at most 3
object mentions per request: at most 64
atoms: at most 512
factors: at most 1024
premises per factor: at most 8
program depth: at most 8
BEA sweeps: at most 64
~~~

There is no automatic semantic retrieval or silent truncation. Oversized scope returns
scope_too_large.

---

# Part XI — Verification and authorization

## 46. Moth structural verifier

The implemented Moth projection verifier checks:

- every accepted predicate hypothesis points to an available source sentence;
- every accepted hypothesis still matches a registered construction for its predicate;
- every rejected hypothesis is marked rejected and has a reason;
- the conflict set equals the incompatibilities reconstructed from accepted fact keys;
- the BEA field hash equals the canonical hash of the field payload;
- the BEA request hash equals the canonical hash of the request payload;
- the request pins the constructed BEA field;
- all four categorical decisions exist;
- no negative factor targets a categorical decision atom;
- atom and factor resource limits are respected.

After this projection check succeeds, Moth requires the unchanged v19 certificate to verify.

## 47. Independence boundary

The current Moth verifier is structurally separate but not a fully independent semantic
implementation. It shares immutable contracts, canonical hashing, and the construction-regex helper
with production grounding. It does not independently rerun BGE from source bytes, independently
recompute object serials, reconstruct decision-support aggregates through a second algorithm, or
compare every stored program field against a separately regenerated program.

Accordingly, Architecture 1.0 claims structural reconstruction and v19 equilibrium verification,
not two independently implemented natural-language interpreters.

## 48. Authorization predicate

Let:

\[
V_M=\operatorname{VerifyMoth}(G,Q,P),
\]

\[
V_B=\operatorname{VerifyV19}(\Phi,R,x^\star,C).
\]

Authorization is:

\[
A=
\begin{cases}
\operatorname{Seal}(G,Q,P,x^\star,C,L) & V_M\land V_B,\\
\operatorname{quarantine} & \text{otherwise},
\end{cases}
\]

where \(L\) is the public factor lineage.

The authorization bundle contains:

~~~text
authorization hash
selected decision
alternative decisions
authorized claim IDs
authorized evidence IDs
opposing evidence IDs
public factor lineage
active dimension IDs and hashes
bound parameters and serials
candidate positive/opposing activations
field/request/program/certificate hashes
uncertainty or quarantine reason
~~~

## 49. Public reasoning lineage

Moth returns a typed, evidence-grounded lineage, for example:

~~~text
tests(Test BackupRecovery, Change Aurora)
fails(Test BackupRecovery)
required_repair(Change Aurora)
decision(Change Aurora, request_changes)
~~~

This lineage is not hidden chain of thought. It is a public proof graph whose nodes and edges are
part of the authorized program.

---

# Part XII — Decoding and MiniMax containment

## 50. Deterministic renderer

Moth always produces a canonical local response first:

~~~text
Decision: request_changes
Target: Change Aurora
Reason: Test BackupRecovery is reported as failing and opposes approval.
Evidence: exact source span and source identity
Verification: certificate hash
~~~

The deterministic response is the authoritative fallback and replay baseline.

## 51. MiniMax role

The reference renderer profile is:

~~~text
provider: MiniMax
model: MiniMax-M2.7
endpoint: Anthropic-compatible messages endpoint
streaming: disabled
attempts: 1
timeout: 20 seconds
provider request maximum: 400 output tokens
accepted proposal text maximum: 1200 characters
~~~

MiniMax receives only:

- the selected authorized claims;
- exact authorized evidence excerpts;
- public lineage;
- disposition and uncertainty;
- required claim and evidence IDs;
- a concise style instruction.

It does not receive permission to reinterpret the input, change the disposition, add advice, create
evidence, or operate the optimizer.

## 52. Proposal validation

The proposal schema is:

~~~json
{
  "text": "Request changes because the required recovery test failed.",
  "claim_ids": ["authorized-claim-id"],
  "evidence_ids": ["authorized-evidence-id"]
}
~~~

Acceptance requires:

\[
\operatorname{claimIDs}(proposal)
=
\operatorname{claimIDs}(A),
\]

\[
\operatorname{evidenceIDs}(proposal)
=
\operatorname{evidenceIDs}(A),
\]

plus:

- exact valid JSON schema;
- no unknown IDs;
- nonempty valid UTF-8 text;
- bounded output length;
- textual containment of the authorized disposition;
- no disposition substitution.

If validation or provider access fails, Moth returns the deterministic response and seals a
MINIMAX_RENDERER_FALLBACK audit.

## 53. Rendering limitation

Exact ID containment is stronger than unconstrained generation, but it does not mathematically
prove that every phrase in provider prose is semantically equivalent to the authorization. For
maximum assurance, users may select the deterministic renderer.

---

# Part XIII — Replay and integrity

## 54. Provider-free replay

The current replay operation loads:

~~~text
v19 field and request
stored result
~~~

It then:

1. disables encoder and model-loading access;
2. reconstructs the sealed BEA field and request;
3. reruns unchanged v19 solve and verify;
4. requires the new certificate identity to equal the stored certificate identity;
5. recomputes and checks the complete stored result hash;
6. returns the stored immutable result without calling MiniMax.

Current replay therefore verifies sealed BEA artifacts, equilibrium, certificate identity, and
result identity. It does not regenerate BGE vectors, rerun initial predicate grounding, reconstruct
authorization, revalidate the stored renderer proposal, or regenerate terminal prose. Those stronger
operations remain requirements for MOTH-Q1 rather than properties of the present replay method.

## 55. Integrity response

Corruption of any of the following must prevent disclosure or produce quarantine:

- source bytes or source hash;
- token-vector blob or row mapping;
- field or overlay generation;
- dimension contract;
- identity serial;
- grounded program;
- atom, factor, or provenance;
- request;
- projection record;
- BEA certificate;
- authorization;
- renderer proposal or audit;
- stored result.

Network use is allowed only by the explicitly enabled output renderer. Request-time BGE access,
assistant-evidence injection, persistent writes during a read-only request, or Parasite v19 mutation
are integrity violations.

---

# Part XIV — Canonical identity and storage

## 56. Canonical hashing

For domain \(d\) and object \(x\):

\[
H_d(x)
=
\operatorname{SHA256}
\left(
\operatorname{ASCII}(d)
\Vert 0x00
\Vert \operatorname{CanonicalJSON}(x)
\right).
\]

Canonical JSON uses sorted keys, stable separators, strict UTF-8, and finite canonical numeric
representations. An object's own identity field is excluded from its identity calculation.

Numeric vector blobs are canonical little-endian float32 bytes and are hashed separately.

## 57. Workspace object graph

The workspace is a content-addressed graph:

~~~text
root
├── source records
│   ├── archived exact bytes
│   ├── compiled-source artifacts
│   └── vector blobs
├── persistent field generations
├── dimension contracts
├── session records
│   ├── user turns
│   └── overlay generations
├── grounded programs
├── BEA fields, requests, and certificates
├── authorizations
├── renderer audits
└── results
~~~

Active pointers are small mutable references updated only after the new immutable target has been
fully written and verified.

## 58. Reference workspace layout

~~~text
WORKSPACE/moth/
  root.json
  active.json
  field.lock
  sources/
  archive/
  compiled/
  vectors/
  generations/
  dimensions/
  active-dimensions/
  sessions/
    SESSION/
      active.json
      turns/
      overlays/
  programs/
  bea/
    fields/
    requests/
    certificates/
  authorizations/
  renderer-audits/
  results/
~~~

---

# Part XV — Runtime flow

## 59. Compile operation

~~~text
caller bytes and metadata
→ strict validation
→ exact source identity
→ deterministic sentence spans
→ WordPiece tokenization
→ deterministic BGE windows
→ final contextual rows
→ float64 normalization
→ canonical float32 blob
→ compiled-source artifact
→ immutable field generation
→ active pointer
~~~

## 60. Ask operation

~~~text
natural-language question
+ pinned persistent generation
+ pinned session overlay
+ active dimension
→ bounded question match
→ exact target identity serial
→ registered predicate grounding
→ generic incompatibility closure
→ explicit-obligation aggregates
→ complete categorical candidates
→ BEA atoms and factors
→ unchanged v19 solve
→ Moth structural verification
→ unchanged v19 verify
→ authorization
→ deterministic answer
→ optional contained MiniMax rendering
→ immutable result
~~~

## 61. Chat-turn operation

~~~text
user turn
→ command/social/question classification
→ compile declarations only
→ publish session overlay
→ pin effective field
→ execute optional question
→ show verified result
→ store assistant text outside evidence field
~~~

## 62. Inspection operation

The terminal may expose:

- active dimension contracts;
- bound object serials;
- accepted and rejected predicate hypotheses;
- generated incompatibilities;
- obligation aggregates;
- complete atom and factor inventory;
- positive and opposing candidate activation;
- selected and alternative decisions;
- exact evidence spans;
- public lineage;
- field, program, certificate, authorization, and result hashes.

Inspection is read-only and cannot change a request after its identity is sealed.

---

# Part XVI — Complexity

## 63. Compilation complexity

For \(N\) content tokens, hidden size \(D=1024\), and transformer cost
\(C_E(N)\), compilation is dominated by encoder inference:

\[
T_{\text{compile}}=O(C_E(N)),
\qquad
S_{\text{vectors}}=O(ND).
\]

The architecture intentionally pays \(O(ND)\) storage to preserve uncompressed token authority.

## 64. Grounding complexity

Let:

- \(S\) be executable sentences;
- \(C\) registered constructions;
- \(B\) successful full-sentence construction captures;
- \(I\) incompatibility schemas;
- \(R\) grounded rules.

The bounded exact-construction grounder is approximately:

\[
T_{\text{ground}}=O(SCB+I+R).
\]

Moth refuses requests whose grounded atom or factor estimates exceed the root limits. It does not
silently retrieve, prune, or truncate.

The present exact-construction implementation does not enumerate every contiguous one-to-four-token
span. Object surfaces are the named capture groups of successful full-sentence construction
matches.

## 65. Equilibrium complexity

For \(A\) atoms, \(F\) factors, and at most \(K=64\) sweeps, the practical v19 work is bounded by:

\[
T_{\text{BEA}}=O(K(A+F))
\]

under the registered sparse factor traversal, with exact implementation behavior delegated to
Parasite v19.

---

# Part XVII — Security, privacy, and failure semantics

## 66. Failure classes

Moth distinguishes:

- invalid caller input;
- bounded unknown or clarification;
- resource-bound refusal;
- incomplete equilibrium;
- structural disagreement;
- equilibrium verification failure;
- integrity quarantine;
- optional renderer failure.

Renderer failure never invalidates an already verified semantic result.

## 67. Network boundary

The core semantic path is local. Network is prohibited for:

- compilation after model acquisition;
- grounding;
- BEA execution;
- verification;
- replay.

Only the explicitly configured output renderer may access the network, and only after authorization.
The provider receives no token vectors or unverified hypotheses.

## 68. Evidence privacy

Exact evidence excerpts may be sent to MiniMax only when rendering is enabled. Deterministic
rendering avoids external disclosure. Token vectors remain local.

## 69. Denial-of-service boundaries

Moth limits sources, sentences, tokens, dimensions, spans, atoms, factors, premises, depth, and BEA
sweeps. A scope that exceeds a limit fails explicitly rather than degrading correctness through
hidden pruning.

---

# Part XVIII — Contracts and public interfaces

## 70. Core immutable contracts

The implementation defines immutable representations for:

~~~text
MothRoot
SourceEnvelope
SourceRecord
TokenAnchor
SentenceAnchor
CompiledSourceArtifact
TokenFieldGeneration
SessionTurn
SessionOverlayGeneration
DimensionProgram
PredicateContract
IncompatibilityContract
RuleContract
AggregateContract
QuestionContract
ObjectBinding
PredicateHypothesis
GroundedRule
GroundedProgram
MothRequest
LatentStateView
RendererProposal
RendererAudit
MothResult
~~~

Each contract has a revision, canonical serialization law, content-derived identity, validation
rules, and bounded references.

## 71. Terminal surface

The installed command is moth. Principal operations are:

~~~text
moth init
moth compile
moth compile-dir
moth ask
moth chat
moth dimensions
moth field
moth session
moth state
moth trace
moth verify
moth replay
moth promote
moth retract
moth qualify
~~~

Human-readable output is derived from the same sealed result as canonical JSON.

## 72. Exit semantics

~~~text
0   verified result or successful mutation
2   unknown, clarification, or bounded abstention
64  invalid caller input
65  integrity failure or quarantine
69  MiniMax unavailable when fallback is disabled
70  configured resource bound exceeded
~~~

---

# Part XIX — Evidence, testing, and qualification status

## 73. Implemented test evidence

At publication of this document, the local implementation evidence includes:

- 17 of 17 focused Moth tests passing;
- 165 of 165 Parasite runtime regression tests passing, including the loopback case when allowed by
  the sandbox;
- a real local BGE compile, ask, verify, and replay smoke test;
- a long-token BGE window-ownership test over 828 WordPieces and 1,024-dimensional rows;
- unchanged SEMANTIC-LTM-ARCH-1.2 content hash;
- unchanged Parasite v19 source boundary.

The reference smoke result selected approve and replayed with certificate and integrity checks
passing. These are implementation tests, not a blind scientific qualification.

## 74. Reference identities

The local reference build recorded:

~~~text
SEMANTIC-LTM-ARCH-1.2:
aa48f246338e53aec4cb8dc407251facc5d5cdab99a4c05777813a50997bf16d

reference BGE model manifest:
6a1208091c91e0c918fd2173f9f91cc3b4be001ec0e2eacb1536fdc6a31b65e5

reference numeric profile:
efeaf0feec3a4ffa7a5a652de99d1d81c647b0c38608c9c22cfee21348918541

software-review-v1 dimension:
566300dc75f364f3159c2c6ab38f0da8f7660abf3f910f79a2d16cca22576f34

consistency-v1 dimension:
bee1a00efe9334c2afeffcf029d47a9855ec2b016f9c0682807bb1327ecd033d
~~~

These identities describe the tested local reference artifacts. A deployed workspace must pin and
report its own complete root.

## 75. MOTH-Q1 remains open

MOTH-Q1 is the registered conversational runtime qualification. It requires frozen public
preflight, blind conversations, causal controls, projection and BEA agreement, renderer containment,
restart/replay, and corruption quarantine.

Until MOTH-Q1 passes:

- Moth is an implemented experimental runtime;
- Architecture 1.0 is an accurate design and implementation document;
- no claim of blind-qualified conversational reliability is authorized.

## 76. Required qualification gates

The intended MOTH-Q1 positive gates are:

~~~text
field reconstruction
live-turn compilation
session isolation
object and parameter binding
question grounding
generic contradiction closure
dimension grounding
decision accuracy
causal-control agreement
projection verification
BEA verification
decoder containment
MiniMax proposal containment
deterministic fallback
restart and replay
corruption quarantine
~~~

Required prohibited counts include:

~~~text
incorrect accepted decisions: 0
pre-BEA answer selections: 0
assistant-derived evidence: 0
MiniMax-derived evidence: 0
MiniMax disposition changes: 0
request-time encoder calls: 0
persistent mutations during request: 0
Parasite-v19 changes: 0
panel leakage: 0
post-freeze changes: 0
~~~

---

# Part XX — Reproduction and change control

## 77. Reproducible initialization

A reproducible workspace pins:

- Moth source-tree hash;
- root-contract hash;
- BGE model, tokenizer, and configuration hashes;
- numeric profile;
- dimension hashes;
- Parasite v19 root hash;
- Python and dependency versions;
- operating system and CPU identity;
- network policy;
- test manifest.

Initialization publishes through a temporary workspace and atomically renames only after root,
model, dimension, and runtime validation.

## 78. Architecture-compatible changes

The following may be added through new immutable revisions without changing the central architecture:

- new exact predicate constructions;
- new typed dimension programs;
- new deterministic renderer styles;
- new source tiers or explicit authority profiles;
- stricter verification;
- improved terminal inspection;
- new bounded domains.

## 79. Architecture-changing modifications

The following require a new architecture revision and fresh qualification:

- using vector geometry to infer predicates;
- adding a parser, relation head, or input-side language model;
- permitting informal natural-language reasoning programs;
- resolving aliases, pronouns, or implicit entities;
- changing decision or incompatibility semantics;
- selecting or pruning candidates before BEA;
- changing Parasite v19;
- allowing renderer output to become evidence;
- mutating published fields;
- adding retrieval that changes candidate coverage.

## 80. Scientific interpretation

Moth demonstrates a concrete and inspectable division of labor:

\[
\text{representation}
\ne
\text{grounding}
\ne
\text{reasoning policy}
\ne
\text{equilibrium}
\ne
\text{rendering}.
\]

Its strongest implemented property is not unrestricted intelligence. It is that each stage has a
clear authority boundary, content-derived artifacts, bounded behavior, and a path to replay and
audit.

The current evidence supports this bounded statement:

> Exact explicit conversational evidence can be compiled into an immutable uncompressed token
> field, grounded under a visible reasoning contract, lowered into unchanged Parasite v19,
> structurally and mechanically verified, and rendered without granting the renderer semantic
> authority.

The current evidence does not yet support this broader statement:

> Arbitrary natural-language token geometry can be autonomously interpreted into correct predicates
> and reasoning programs.

That broader bridge would require a separately registered architecture and experiment.

---

# Appendix A — Formal end-to-end object graph

Let:

\[
\Sigma=(P_n,O_t,\mathcal{D},q).
\]

The request pins:

\[
G_t=P_n\oplus O_t,
\qquad
Q=H_{\text{request}}(G_t,\mathcal{D},q).
\]

Grounding creates:

\[
\mathcal{H}
=
\operatorname{EnumerateRegisteredHypotheses}(G_t,\mathcal{D},q),
\]

\[
\mathcal{B}
=
\operatorname{BindExactIdentities}(\mathcal{H}),
\]

\[
\mathcal{K}
=
\operatorname{ConflictClosure}(\mathcal{B},\mathcal{I}),
\]

\[
\mathcal{U}
=
\operatorname{ObligationAggregates}(\mathcal{B},\mathcal{G}),
\]

\[
P=
\operatorname{Ground}
(\mathcal{B},\mathcal{K},\mathcal{U},\Delta,\mathcal{W}).
\]

Lowering creates:

\[
(\Phi,R,\rho)
=
\mathcal{L}(G_t,Q,P).
\]

Parasite computes:

\[
x^\star
=
\operatorname{solve}_{v19}(\Phi,R,\rho).
\]

Verification produces:

\[
C=
\operatorname{verify}_{v19}(\Phi,R,\rho,x^\star),
\]

\[
V_M=
\operatorname{verify}_{Moth}(G_t,Q,P,\Phi,R).
\]

Authorization and rendering are:

\[
A=
\operatorname{authorize}(x^\star,C,P)
\quad\text{iff}\quad V_M\land C.verified,
\]

\[
y_0=\operatorname{DeterministicRender}(A),
\]

\[
y=
\begin{cases}
\operatorname{MiniMaxRender}(A) & \text{proposal is contained},\\
y_0 & \text{otherwise}.
\end{cases}
\]

The immutable result is:

\[
Y=
H_{\text{result}}
(G_t,Q,P,\Phi,R,x^\star,C,A,y,\operatorname{audit}).
\]

# Appendix B — Minimum auditable lineage

Every disclosed decision must be reconstructable through:

~~~text
exact question bytes
→ question construction and target capture
→ target identity serial
→ exact evidence sentence bytes
→ predicate construction and parameter captures
→ accepted predicate atoms
→ conflict and aggregate derivations
→ decision support factors
→ v19 candidate state
→ verified disposition
→ authorization claims and evidence
→ rendered response
~~~

If any link is missing, inconsistent, corrupted, or unverifiable, the result is not authorized.

# Appendix C — Design principles

1. Store evidence, not answers.
2. Preserve token rows rather than silently compressing semantic authority.
3. Make reasoning dimensions explicit, typed, hashable, and inspectable.
4. Bind only explicit objects in v1.
5. Generate contradictions generically from declared incompatibilities.
6. Use closed-world completion only for explicit obligations.
7. Keep all categorical candidates present until equilibrium.
8. Never use negative categorical decisions as answer atoms.
9. Treat Parasite v19 as read-only equilibrium authority.
10. Verify before rendering.
11. Keep provider prose outside the evidence system.
12. Make every mutation immutable and every replay provider-free.
13. State limitations as part of the architecture.
14. Require a new revision and experiment when an authority boundary changes.

---

End of Moth Architecture 1.0.
