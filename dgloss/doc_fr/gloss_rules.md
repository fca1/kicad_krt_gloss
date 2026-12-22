# Track Gloss — spécification de référence

Ce document fixe les règles fonctionnelles et les invariants. Pour une
présentation accessible du fonctionnement du Gloss, voir
[`gloss_explain.md`](gloss_explain.md).

## Finalité

Track Gloss est un traitement final d'un routage existant. Il améliore sa
géométrie sans effectuer d'autoroutage et sans modifier le dessin autrement
que par ce traitement final.

La finalité est la qualité géométrique du routage. La réduction de longueur est un bénéfice possible. Une piste
redevenue droite, un décrochement supprimé ou une meilleure arrivée sur
un pad justifient un calcul même si la longueur économisée est faible.
Les contraintes de connectivité, de largeur, d’édition, d’obstacles,
d’orientation et de corridor restent impératives.

Pour StepSlider, accepter aussi un raccourcissement inférieur au pas si
le nombre de tronçons diminue. La longueur minimale des nouveaux tronçons
reste contrôlée. Dans le choix conjoint entre transformations admissibles,
un coude supprimé ou une entrée CMS améliorée pèse un pas de grille.
Cette pondération ne crée aucune autorisation d’allongement. Les règles
propres aux mouvements de vias et à la finition continuent de s’appliquer.

Une destination plus courte mais
inaccessible dans le corridor ne prouve pas qu'une réduction intermédiaire est
impossible. Les raccordements entre segments doivent être examinés en plus de
leurs directions individuelles. Les transformations de vias, pads ou jonctions
peuvent rendre une nouvelle réduction locale possible ; les nets concernés sont
réexaminés avant la certification finale, indépendamment de l'activation de G4.

## Choix des cycles et finition en 5.9.3

Comparer le cuivre retenu après les reprises DRC au dernier état accepté.
Préférer moins de virages à 90° ou plus, puis le bilan des coudes,
décrochements, segments sous le pas, vias et entrées CMS. Chaque amélioration
compte pour une unité, chaque dégradation en retire une. En cas d'égalité,
comparer le nombre de passages mieux et moins bien équilibrés à ancrages
identiques. La longueur départage les bilans égaux. Le seuil relatif ne doit
pas arrêter une passe qui améliore la géométrie. Pour les passes internes
avant centrage, les espacements ne sont pas encore évalués.

Pendant la simplification initiale, une correction CMS peut utiliser au maximum la moitié du petit côté
de la pastille améliorée pour le raccord traité, sans coude supplémentaire.
Le centrage utilise la place libre du canal. Ces marges sont comptabilisées
dans la validation. Le contrôle des largeurs et des distances reste obligatoire.

Après les cycles, la finition CMS peut ajouter des coudes et dépasser cette
limite si elle améliore l’angle visible du raccord traité, sans perte ni
dégradation des autres arrivées mesurables. La longueur reste un critère
objectif pour départager et simplifier les solutions admissibles. Après
le centrage final, réunir les droites colinéaires compatibles puis examiner
les escaliers convertibles en arcs tangents. Ne jamais fusionner deux arcs.

## Définition

- Une graine est un segment KRT explicitement désigné comme point de départ
  d'une transformation.
- Une branche élémentaire est le chemin maximal non ramifié contenant sa
  graine. Elle s'arrête à un pad, une extrémité libre ou une jonction T/X.
  Elle reste continue à travers un changement de largeur, un changement de
  couche et un via qui ne constitue pas lui-même une ramification.
- **MO3 — Éléments fixes et protégés.** Un élément fixe, verrouillé ou protégé
  conserve sa position, sa géométrie et ses attributs. Il peut servir d'ancre
  ou d'obstacle, mais aucune étape du gloss ne peut le déplacer, le remplacer
  ou le modifier. Une mobilité n'est autorisée que lorsqu'une règle la prévoit
  explicitement et que toutes ses conditions sont satisfaites.

### Corridor admissible

Un corridor admissible est l'ensemble des positions accessibles à un élément
électrique depuis sa géométrie initiale par une déformation continue qui
respecte, à chaque instant, les clearances, l'épaisseur du cuivre, la
connectivité, les ancres fixes et le périmètre modifiable.

**L'élément ne peut ni traverser un obstacle, ni le sauter pour passer d'un côté
à l'autre**, même si les géométries initiale et finale sont toutes deux valides.
Cette interdiction concerne tout le déplacement : une piste, un via mobile ou
une jonction mobile doivent la respecter avec leurs segments incidents.

Un contournement n'est admissible que s'il existe une déformation continue
entièrement autorisée. Vérifier uniquement la destination ne démontre donc pas
le respect du corridor. Le corridor n'est ni une bande de largeur fixe autour
de la piste, ni une région définie par la grille : ses limites proviennent des
obstacles et des contraintes applicables, dont KRT reste l'autorité.

Lorsqu'un certificat ne teste qu'une déformation particulière, son échec
signifie que cette déformation n'est pas certifiée ; il ne prouve pas qu'aucune
autre déformation admissible n'existe.

![Un mouvement continu admissible contourne les obstacles ; un trajet direct qui les traverse est refusé.](../../docs/assets/admissible-corridor.png)

## Règles de la 5.8.0 conservées en 5.9.3

Avec les vias mobiles activés et le corridor désactivé, un seul via peut
disparaître si le changement de couche est assuré par le pad traversant
métallisé qui termine exactement la chaîne du même net. La proximité
seule ne suffit pas. Préserver les paires de vias, les éléments protégés,
les contacts supplémentaires et les nets propriétaires de zones.
La suppression et le raccordement sont indivisibles. Exiger un gain
supérieur au pas ou moins de segments à longueur égale.

Une reprise facultative de faible intérêt peut être abandonnée quand un
résultat est déjà certifié. Aucun contrôle obligatoire ne peut être omis.

## Règles générales de validation — V5.3.0

- L’optimisation porte sur le routage existant. Les positions candidates dérivent des formes de cuivre, des ancrages, des distances applicables et de la résolution native. Ne pas introduire de distance arbitraire propre à un connecteur ou à une direction.
- Le pas utile guide les réductions. Une simplification à longueur égale, une entrée de pastille autorisée et le centrage facultatif ont leurs propres critères. Le centrage peut allonger les raccords pour équilibrer les marges libres. Il intervient après la réduction, ne modifie ni les largeurs ni les points fixes et ne doit pas annuler un contact de via.
- **Center and spread tracks** avec **Intra-component only** exige deux pastilles distinctes en regard sur une même empreinte, CMS ou traversantes métallisées, présentes sur la couche de la piste. Les N pistes du passage partagent N + 1 marges libres sur une section commune. Dans ce mode, une piste ou un via ne peut pas servir de limite extérieure. En mode général, le cuivre voisin des autres nets peut délimiter le passage. La même règle vaut pour la notation des résultats. La marge libre est calculée après déduction des largeurs et de l’isolement requis. À règles identiques, une piste isolée vise des espaces égaux. Un faisceau doit rester admissible dans son ensemble. Les pads CMS de la face opposée ne sont pas projetés. Le centrage actuel déplace la partie centrale de trois segments raccordés. Cette option ne déplace pas elle-même une terminaison sur via.
- Vérifier le balayage des vias, y compris les croisements en milieu de trajet et les perçages oblongs. L’absence de conflit aux deux extrémités ne suffit pas.
- Préserver les connexions existantes entre pastilles, vias et zones, y compris hors de la portée modifiable. Aucun nouveau défaut DRC ni aggravation d’un défaut existant n’est admis. Comparer les constats physiques avec le cuivre d’entrée. Un simple décompte ne permet pas de conclure.
- Un refus local peut déclencher une reprise par net, couche ou groupe de modifications solidaires. Ne jamais séparer un via déplacé de ses raccordements. Revalider le résultat combiné par G5 puis par le DRC KiCad complet, avec remplissage des zones. Les résultats d’essais indépendants ne sont pas cumulables sans nouvelle validation.
- Le budget couvre les cycles, leurs centrages, les finitions et les contrôles. Seuls le dernier centrage et sa validation peuvent le dépasser. Il ne justifie aucune réduction des contrôles. Avant application, une annulation ou l’absence de candidat certifié laisse le cuivre intact. Un incident technique ne vaut jamais autorisation d’appliquer un résultat.

## Exclusion

Avant toute transformation, les nets suivants sont exclus intégralement de la
portée modifiable :

1. groupes à longueur ou temps imposé ;
2. paires différentielles détectées si **Protect differential pairs** est activé ;
3. nets avec contrainte d'impédance ;
4. nets contenant du cuivre verrouillé, piste ou via ;
5. nets dont les arcs ne peuvent pas être représentés en sécurité. Les arcs pris en charge restent des ancrages pour la recherche sur segments.

Ces exclusions restent des obstacles pour les autres nets. Une sélection
explicite ne lève pas leur protection.

Le bilan compare le cuivre reçu et le cuivre finalement retenu. Le plugin ne lance pas de lissage KRT préalable implicite. Distinguer une proposition intermédiaire des changements effectivement appliqués.

## Portée

- Le gloss traite des nets complets ou les branches élémentaires désignées.
- Hors portée, le reste du net est conservé et participe aux mêmes contrôles
  de topologie et d'obstacles que le cuivre des autres nets.
- Une connexion est considérée de pad fixe à pad fixe et reste continue à
  travers ses vias.
- Seul le cuivre appartenant à la connexion examinée peut être modifié ; tout
  autre cuivre demeure un obstacle.
- Un changement de largeur ne constitue pas à lui seul une terminaison ou une
  coupure de connexion.
- Aucune apparence supposée ne confère une protection implicite à une piste.

## Points imposés et topologie

### Pads

Le point d'arrivée natif du pad, généralement son centre, est fixe. Une piste
ne choisit pas arbitrairement un autre point sur son bord. Le raccord final au
pad reste octolinéaire.

### Vias

Un via fixe est une articulation traversée par la connexion, pas une
terminaison. Un via ne peut être mobile que si les quatre conditions suivantes
sont toutes satisfaites :

1. exactement deux segments du même net lui sont incidents ;
2. ces segments appartiennent à deux couches de cuivre différentes ;
3. les deux côtés appartiennent intégralement à la portée modifiable ;
4. aucune contrainte native ne fixe sa position.

Lorsqu'un via est mobile, son diamètre, son percement, son type, son net et sa
plage de couches restent inchangés. Sa position initiale demeure une solution
de repli valide.

![Le déplacement d'un via n'est retenu que lorsqu'il raccourcit les deux portions de piste qui y aboutissent.](../../docs/assets/mobile-via-reduces-length.png)

Pour le repli ViaNudger de G3.4, le gain de longueur doit dépasser le pas
utile augmenté d’un pas par coude supplémentaire. Le calcul inclut le
raccord à un prolongement unique. Ce seuil local ne garantit pas une
diminution du nombre de coudes sur toute la carte.

### Transitions de largeur

Une transition sans pad, via, verrou ni ramification n'est pas une ancre imposée.
Une réduction locale peut déplacer cette transition avec les segments incidents,
sans changer les deux largeurs ni déplacer les ancres extérieures. La suppression
d'un segment ne doit pas supprimer une largeur distincte : le segment absorbé
partage la largeur d'un voisin. Les contrôles utilisent la largeur physique de
chaque portion et certifient leur mouvement conjoint ainsi que la connectivité.

### T et nœuds

Dans un T constitué de deux segments colinéaires formant un rail et d'une
branche, le raccord de la branche peut se déplacer sur le rail sans déplacer
celui-ci. La branche peut être perpendiculaire au rail : cet angle de 90° est
autorisé et peut être la solution minimale. Il ne doit pas être confondu avec
un coude parasite à 90° à l'autre extrémité de la branche.

Une variante peut autoriser un T sans couple colinéaire : chacun des trois
segments est successivement considéré comme branche et les deux autres comme
rails possibles. Après déplacement, tout coude parasite à 90° laissé à
l'ancien nœud est simplifié selon les règles générales du gloss. Lorsque cette
variante est désactivée, le nœud sans couple colinéaire reste fixe. Pads et vias
fixes ont priorité sur la mobilité d'un raccord.
