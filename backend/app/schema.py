import strawberry
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from strawberry.types import Info

from app import models


@strawberry.type
class Tag:
    id: int
    name: str


@strawberry.type
class Ingredient:
    id: int
    name: str
    amount: str


@strawberry.type
class Recipe:
    id: int
    title: str
    description: str
    instructions: str
    minutes: int
    author: str
    tags: list[Tag]
    ingredients: list[Ingredient]


@strawberry.input
class IngredientInput:
    name: str
    amount: str


@strawberry.input
class RecipeInput:
    title: str
    description: str
    instructions: str
    minutes: int
    author: str
    tags: list[str]
    ingredients: list[IngredientInput]


def _with_relations():
    return select(models.Recipe).options(
        selectinload(models.Recipe.ingredients), selectinload(models.Recipe.tags)
    )


def _load(db: Session, recipe_id: int) -> models.Recipe | None:
    return db.scalar(_with_relations().where(models.Recipe.id == recipe_id))


def _apply(db: Session, recipe: models.Recipe, data: RecipeInput) -> None:
    recipe.title = data.title
    recipe.description = data.description
    recipe.instructions = data.instructions
    recipe.minutes = data.minutes
    recipe.author = data.author
    recipe.ingredients = [
        models.Ingredient(name=i.name, amount=i.amount, sort_order=n)
        for n, i in enumerate(data.ingredients)
    ]
    names = list(dict.fromkeys(t.strip() for t in data.tags if t.strip()))
    existing = {t.name: t for t in db.scalars(select(models.Tag).where(models.Tag.name.in_(names)))}
    recipe.tags = [existing.get(n) or models.Tag(name=n) for n in names]


def _require(db: Session, recipe_id: int) -> models.Recipe:
    recipe = _load(db, recipe_id)
    if recipe is None:
        raise ValueError(f"Recipe {recipe_id} not found")
    return recipe


@strawberry.type
class Query:
    @strawberry.field
    def recipes(
        self, info: Info, author: str | None = None, tag: str | None = None
    ) -> list[Recipe]:
        stmt = _with_relations().order_by(models.Recipe.id)
        # 絞り込みの引数も前後の空白を除く（作成時はタグ名を strip して保存
        # しているため、絞り込み側も揃えないと " 和食" が 0 件になる）。
        if author is not None:
            stmt = stmt.where(models.Recipe.author == author.strip())
        if tag is not None:
            stmt = stmt.where(models.Recipe.tags.any(models.Tag.name == tag.strip()))
        return info.context["db"].scalars(stmt).all()

    @strawberry.field
    def recipe(self, info: Info, id: int) -> Recipe | None:
        return _load(info.context["db"], id)


@strawberry.type
class Mutation:
    @strawberry.mutation
    def create_recipe(self, info: Info, input: RecipeInput) -> Recipe:
        db = info.context["db"]
        recipe = models.Recipe()
        _apply(db, recipe, input)
        db.add(recipe)
        db.commit()
        return _load(db, recipe.id)

    @strawberry.mutation
    def update_recipe(self, info: Info, id: int, input: RecipeInput) -> Recipe:
        db = info.context["db"]
        _apply(db, _require(db, id), input)
        db.commit()
        return _load(db, id)

    @strawberry.mutation
    def delete_recipe(self, info: Info, id: int) -> bool:
        db = info.context["db"]
        db.delete(_require(db, id))
        db.commit()
        return True


schema = strawberry.Schema(query=Query, mutation=Mutation)
